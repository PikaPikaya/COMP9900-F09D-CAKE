"""
Schedule Conflict Detection Script

Purpose:
- Fetch new emails from Gmail API (since last check)
- Use LLM to extract schedule events (with or without specific times)
- Query Google Calendar API for existing events in the relevant time range
- Detect conflicts using configurable buffer time (SCHEDULE_CONFLICT_BUFFER_MINUTES)
- Store all events and conflicts in data/meetings.md
- Send Telegram notifications for newly detected conflicts

Memory file: data/meetings.md (independent from main memory.md)

Memory keys used:
  last-check-timestamp     - ISO 8601 UTC timestamp of last successful run
  events-pending           - Future events extracted from emails (auto-cleaned on expiry)
  conflicts-detected       - All detected conflicts with full details
  notified-conflict-ids    - IDs of conflicts already notified via Telegram

Usage:
    python cron/detect_schedule_conflicts.py
    python cron/detect_schedule_conflicts.py --dry-run
    python cron/detect_schedule_conflicts.py --days-back 7
"""

from __future__ import annotations

import argparse
import hashlib
import html
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, Field

# ---------------------------------------------------------------------------
# Project root setup
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from connectonion import Memory  # noqa: E402
from connectonion.llm_do import llm_do  # noqa: E402

# Load .env for GOOGLE_* and SCHEDULE_* variables
try:
    from dotenv import load_dotenv

    load_dotenv(PROJECT_ROOT / ".env")
except ImportError:
    pass  # dotenv optional; env vars may be set by the OS/cron scheduler

# ---------------------------------------------------------------------------
# Configuration from environment
# ---------------------------------------------------------------------------
# Double-sided buffer: events within BUFFER minutes before OR after another
# event are considered a potential conflict (medium severity).
_BUFFER_MINUTES = int(os.getenv("SCHEDULE_CONFLICT_BUFFER_MINUTES", "30"))

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
MEETINGS_MEMORY_FILE = PROJECT_ROOT / "data" / "meetings.md"
PROMPT_PATH = PROJECT_ROOT / "prompts" / "detect_schedule.md"
MODEL = "co/gemini-2.5-flash"

# Separator used between records inside a memory section
_RECORD_SEP = "\n---\n"


# ===========================================================================
# Pydantic Models
# ===========================================================================


class ExtractedEvent(BaseModel):
    """Single schedule event extracted from an email by the LLM."""

    source_email_id: str
    from_email: str
    subject: str
    title: str
    has_specific_time: bool
    start_time: Optional[str] = None  # ISO 8601 with tz
    end_time: Optional[str] = None  # ISO 8601 with tz
    date_mentioned: Optional[str] = None  # e.g. "Friday (2026-04-05)"
    location: Optional[str] = None
    attendees: list[str] = Field(default_factory=list)
    description: str = ""
    is_recurring: bool = False
    recurrence_pattern: Optional[str] = None
    next_occurrence: Optional[str] = None


class EventBatch(BaseModel):
    """Batch result returned by the LLM for a set of emails."""

    events: list[ExtractedEvent]


# ===========================================================================
# Logging
# ===========================================================================


def _log(message: str) -> None:
    """Print a timestamped log line."""
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{ts}] {message}", flush=True)


# ===========================================================================
# Time Helpers
# ===========================================================================


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _utc_now_line(now: Optional[datetime] = None) -> str:
    """Single-line UTC timestamp string for LLM context."""
    t = _utc_now() if now is None else now
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    else:
        t = t.astimezone(timezone.utc)
    weekday = t.strftime("%A")
    h12 = t.hour % 12 or 12
    am_pm = "AM" if t.hour < 12 else "PM"
    return f"{t.strftime('%Y-%m-%d')} {weekday} {h12}:{t.minute:02d} {am_pm} UTC"


def _parse_email_date(date_str: str) -> Optional[datetime]:
    """Parse RFC 2822 or ISO 8601 date string to timezone-aware datetime."""
    if not date_str:
        return None
    try:
        return parsedate_to_datetime(date_str)
    except (ValueError, TypeError):
        pass
    try:
        return datetime.fromisoformat(date_str.replace("Z", "+00:00"))
    except (ValueError, TypeError):
        pass
    _log(f"WARNING: Could not parse date: {date_str!r}")
    return None


def _parse_iso(dt_str: Optional[str]) -> Optional[datetime]:
    """Parse an ISO 8601 string (possibly from LLM output) to datetime."""
    if not dt_str:
        return None
    try:
        return datetime.fromisoformat(dt_str.replace("Z", "+00:00"))
    except (ValueError, TypeError):
        return None


def _ensure_utc(dt: datetime) -> datetime:
    """Attach UTC if the datetime is naive."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _conflict_id(ev1_id: str, ev2_id: str, detected_date: str) -> str:
    """Deterministic short ID for a conflict between two events."""
    raw = f"{ev1_id}|{ev2_id}|{detected_date}"
    return "conf_" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:12]


# ===========================================================================
# Gmail Fetching  (mirrors pattern from detect_urgent_emails.py)
# ===========================================================================


def _fetch_emails_since(after: datetime, max_results: int = 200) -> list[dict]:
    """
    Fetch inbox emails received after `after` via the Gmail API.

    Returns list of dicts: id, thread_id, from_email, to_email,
    subject, date, snippet, body_snippet, parsed_date.
    """
    from connectonion import Gmail

    gmail = Gmail()
    service = gmail._get_service()

    after_date_str = after.strftime("%Y/%m/%d")
    query = f"in:inbox after:{after_date_str}"

    # --- collect message IDs ---
    messages: list[dict] = []
    page_token = None
    while len(messages) < max_results:
        resp = (
            service.users()
            .messages()
            .list(
                userId="me",
                q=query,
                maxResults=min(100, max_results - len(messages)),
                pageToken=page_token,
            )
            .execute()
        )
        batch = resp.get("messages", [])
        if not batch:
            break
        messages.extend(batch)
        page_token = resp.get("nextPageToken")
        if not page_token:
            break

    if not messages:
        return []

    # --- fetch metadata + snippet ---
    emails: list[dict] = []
    for msg in messages:
        try:
            message = (
                service.users()
                .messages()
                .get(
                    userId="me",
                    id=msg["id"],
                    format="metadata",
                    metadataHeaders=["From", "To", "Subject", "Date"],
                )
                .execute()
            )
            headers = {
                h["name"]: h["value"]
                for h in message.get("payload", {}).get("headers", [])
            }
            parsed_date = _parse_email_date(headers.get("Date", ""))

            # Only keep emails strictly after the last-check timestamp
            if parsed_date and _ensure_utc(parsed_date) > _ensure_utc(after):
                emails.append(
                    {
                        "id": msg["id"],
                        "thread_id": message.get("threadId", ""),
                        "from_email": headers.get("From", ""),
                        "to_email": headers.get("To", ""),
                        "subject": headers.get("Subject", ""),
                        "date": headers.get("Date", ""),
                        "snippet": html.unescape(message.get("snippet", "")),
                        "parsed_date": parsed_date,
                    }
                )
        except Exception as exc:
            _log(f"WARNING: Could not fetch message {msg['id']}: {exc}")

    emails.sort(key=lambda e: e["parsed_date"])
    return emails


# ===========================================================================
# Google Calendar Fetching
# ===========================================================================


def _fetch_calendar_events(time_min: datetime, time_max: datetime) -> list[dict]:
    """
    Fetch Google Calendar events between time_min and time_max.

    Returns list of dicts: cal_id, title, start_dt, end_dt, location,
    attendees, is_all_day.
    """
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    creds = Credentials(
        token=os.getenv("GOOGLE_ACCESS_TOKEN"),
        refresh_token=os.getenv("GOOGLE_REFRESH_TOKEN"),
        token_uri="https://oauth2.googleapis.com/token",
        client_id=os.getenv("GOOGLE_CLIENT_ID", ""),
        client_secret=os.getenv("GOOGLE_CLIENT_SECRET", ""),
        scopes=["https://www.googleapis.com/auth/calendar.readonly"],
    )

    service = build("calendar", "v3", credentials=creds)

    time_min_str = _ensure_utc(time_min).isoformat()
    time_max_str = _ensure_utc(time_max).isoformat()

    result = (
        service.events()
        .list(
            calendarId="primary",
            timeMin=time_min_str,
            timeMax=time_max_str,
            maxResults=250,
            singleEvents=True,  # expand recurring events into instances
            orderBy="startTime",
        )
        .execute()
    )

    cal_events: list[dict] = []
    for item in result.get("items", []):
        start_raw = item["start"].get("dateTime") or item["start"].get("date", "")
        end_raw = item["end"].get("dateTime") or item["end"].get("date", "")
        is_all_day = "date" in item["start"] and "dateTime" not in item["start"]

        start_dt = _parse_iso(start_raw)
        end_dt = _parse_iso(end_raw)

        # For all-day events, treat as start of that day in UTC
        if is_all_day and start_dt is None:
            try:
                start_dt = datetime.fromisoformat(start_raw).replace(
                    tzinfo=timezone.utc
                )
                end_dt = start_dt + timedelta(hours=23, minutes=59)
            except ValueError:
                continue

        if start_dt is None:
            continue

        attendees = [
            a.get("email", "") for a in item.get("attendees", []) if a.get("email")
        ]

        cal_events.append(
            {
                "cal_id": item.get("id", ""),
                "title": item.get("summary", "(no title)"),
                "start_dt": start_dt,
                "end_dt": end_dt,
                "location": item.get("location", ""),
                "attendees": attendees,
                "is_all_day": is_all_day,
            }
        )
    return cal_events


# ===========================================================================
# LLM Event Extraction
# ===========================================================================


def _format_emails_for_llm(emails: list[dict], now: Optional[datetime] = None) -> str:
    """Build the user message sent to the LLM for event extraction."""
    lines = [
        "=== CURRENT TIME ===",
        _utc_now_line(now),
        "",
        "=== EMAILS TO ANALYZE ===",
        "",
    ]
    for i, email in enumerate(emails, 1):
        lines.append(f"Email #{i}:")
        lines.append(f"  ID: {email['id']}")
        lines.append(f"  From: {email['from_email']}")
        lines.append(f"  Subject: {email['subject']}")
        lines.append(f"  Date: {email['date']}")
        snippet = email.get("snippet", "")
        lines.append(f"  Body/Snippet: {snippet[:500]}")
        lines.append("")
    return "\n".join(lines)


def _extract_events_with_llm(emails: list[dict]) -> list[ExtractedEvent]:
    """Call the LLM to extract schedule events from a list of emails."""
    if not emails:
        return []

    llm_input = _format_emails_for_llm(emails)

    try:
        result: EventBatch = llm_do(
            input=llm_input,
            output=EventBatch,
            system_prompt=str(PROMPT_PATH),
            model=MODEL,
        )
        return result.events
    except Exception as exc:
        _log(f"ERROR: LLM event extraction failed: {exc}")
        return []


# ===========================================================================
# Conflict Detection
# ===========================================================================


def _times_conflict(
    start_a: datetime,
    end_a: datetime,
    start_b: datetime,
    end_b: datetime,
    buffer_minutes: int,
) -> tuple[str, int]:
    """
    Check whether two time intervals conflict (with optional buffer).

    Returns:
        (conflict_type, overlap_minutes) where conflict_type is one of:
        "time_overlap"        – actual time blocks physically overlap
        "buffer_zone_conflict" – gap exists but smaller than the buffer
        ""                    – no conflict
    """
    sa = _ensure_utc(start_a)
    ea = _ensure_utc(end_a)
    sb = _ensure_utc(start_b)
    eb = _ensure_utc(end_b)

    # 1. Check direct overlap
    overlap_start = max(sa, sb)
    overlap_end = min(ea, eb)
    if overlap_start < overlap_end:
        mins = int((overlap_end - overlap_start).total_seconds() / 60)
        return "time_overlap", mins

    # 2. Check buffer-zone conflict
    buf = timedelta(minutes=buffer_minutes)
    # Gap between the two events (always non-negative here)
    if ea <= sb:
        gap = (sb - ea).total_seconds() / 60
    else:
        gap = (sa - eb).total_seconds() / 60

    if 0 <= gap < buffer_minutes:
        return "buffer_zone_conflict", int(gap)

    return "", 0


def _severity(conflict_type: str) -> str:
    return "high" if conflict_type == "time_overlap" else "medium"


def _detect_conflicts(
    email_events: list[ExtractedEvent],
    cal_events: list[dict],
    buffer_minutes: int,
    today: datetime,
) -> list[dict]:
    """
    Cross-check extracted email events against existing Google Calendar events.

    Returns a list of conflict dicts ready to be serialised to meetings.md.
    """
    conflicts: list[dict] = []
    detected_at = _utc_now().isoformat()
    date_str = today.strftime("%Y%m%d")

    # Track same-day deadline accumulation (events without specific time)
    date_to_no_time_events: dict[str, list[ExtractedEvent]] = {}

    for ev in email_events:
        # ---- Timed events: compare against each calendar slot ----
        if ev.has_specific_time and ev.start_time:
            ev_start = _parse_iso(ev.start_time)
            ev_end = _parse_iso(ev.end_time) if ev.end_time else None
            if ev_start is None:
                continue
            if ev_end is None:
                ev_end = ev_start + timedelta(hours=1)  # default 1-hour duration

            for cal in cal_events:
                cal_start = cal["start_dt"]
                cal_end = cal["end_dt"]
                if cal_end is None:
                    cal_end = cal_start + timedelta(hours=1)

                if cal.get("is_all_day"):
                    # All-day events: treat as same-day overload when timed
                    # event falls on same calendar day
                    ev_date = _ensure_utc(ev_start).date()
                    cal_date = _ensure_utc(cal_start).date()
                    if ev_date == cal_date:
                        cid = _conflict_id(ev.source_email_id, cal["cal_id"], date_str)
                        conflicts.append(
                            _build_conflict(
                                conflict_id=cid,
                                detected_at=detected_at,
                                severity="low",
                                conflict_type="same_day_overlap",
                                ev1_id=ev.source_email_id,
                                ev1_title=ev.title,
                                ev1_time=f"{ev_start.isoformat()} (from email)",
                                ev2_id=cal["cal_id"],
                                ev2_title=cal["title"],
                                ev2_time=f"{cal_start.date()} (all-day calendar event)",
                                overlap_minutes=None,
                                buffer_used=None,
                                reason=(
                                    f"Email event '{ev.title}' occurs on the same day "
                                    f"as all-day calendar event '{cal['title']}'"
                                ),
                            )
                        )
                    continue

                conflict_type, overlap_mins = _times_conflict(
                    ev_start, ev_end, cal_start, cal_end, buffer_minutes
                )
                if conflict_type:
                    cid = _conflict_id(ev.source_email_id, cal["cal_id"], date_str)
                    ev1_time = f"{ev_start.isoformat()} – {ev_end.isoformat()}"
                    ev2_time = f"{cal_start.isoformat()} – {cal_end.isoformat()}"
                    if conflict_type == "buffer_zone_conflict":
                        reason = (
                            f"Only {overlap_mins} min gap between events "
                            f"(configured buffer: {buffer_minutes} min)"
                        )
                        buf_used: Optional[int] = buffer_minutes
                        ov_mins: Optional[int] = None
                    else:
                        reason = f"Events overlap by {overlap_mins} min"
                        buf_used = None
                        ov_mins = overlap_mins

                    conflicts.append(
                        _build_conflict(
                            conflict_id=cid,
                            detected_at=detected_at,
                            severity=_severity(conflict_type),
                            conflict_type=conflict_type,
                            ev1_id=ev.source_email_id,
                            ev1_title=ev.title,
                            ev1_time=ev1_time,
                            ev2_id=cal["cal_id"],
                            ev2_title=cal["title"],
                            ev2_time=ev2_time,
                            overlap_minutes=ov_mins,
                            buffer_used=buf_used,
                            reason=reason,
                        )
                    )

        else:
            # ---- Date-only events: track same-day accumulation ----
            if ev.date_mentioned:
                # Extract date string key (normalise)
                date_key = ev.date_mentioned
                date_to_no_time_events.setdefault(date_key, []).append(ev)

    # ---- Same-day deadline overload detection ----
    for date_key, evs in date_to_no_time_events.items():
        if len(evs) >= 2:
            # Report every unique pair
            for i in range(len(evs)):
                for j in range(i + 1, len(evs)):
                    a, b = evs[i], evs[j]
                    cid = _conflict_id(a.source_email_id, b.source_email_id, date_str)
                    conflicts.append(
                        _build_conflict(
                            conflict_id=cid,
                            detected_at=detected_at,
                            severity="medium",
                            conflict_type="same_day_multiple_deadlines",
                            ev1_id=a.source_email_id,
                            ev1_title=a.title,
                            ev1_time=a.date_mentioned or date_key,
                            ev2_id=b.source_email_id,
                            ev2_title=b.title,
                            ev2_time=b.date_mentioned or date_key,
                            overlap_minutes=None,
                            buffer_used=None,
                            reason=(
                                f"Multiple deadlines/events on {date_key} "
                                "without specific times — potential workload conflict"
                            ),
                        )
                    )

    return conflicts


def _build_conflict(
    *,
    conflict_id: str,
    detected_at: str,
    severity: str,
    conflict_type: str,
    ev1_id: str,
    ev1_title: str,
    ev1_time: str,
    ev2_id: str,
    ev2_title: str,
    ev2_time: str,
    overlap_minutes: Optional[int],
    buffer_used: Optional[int],
    reason: str,
) -> dict:
    return {
        "conflict_id": conflict_id,
        "detected_at": detected_at,
        "severity": severity,
        "conflict_type": conflict_type,
        "ev1_id": ev1_id,
        "ev1_title": ev1_title,
        "ev1_time": ev1_time,
        "ev2_id": ev2_id,
        "ev2_title": ev2_title,
        "ev2_time": ev2_time,
        "overlap_minutes": overlap_minutes,
        "buffer_used": buffer_used,
        "reason": reason,
        "notified_telegram": False,
        "notified_at": None,
    }


# ===========================================================================
# Memory Serialisation / Deserialisation
# ===========================================================================


def _event_to_md(ev: ExtractedEvent, extracted_at: str) -> str:
    """Serialise an ExtractedEvent to a meetings.md record block."""
    lines = [
        f"event_id: email_{ev.source_email_id}",
        f"source_email_id: {ev.source_email_id}",
        f"from_email: {ev.from_email}",
        f"subject: {ev.subject}",
        f"title: {ev.title}",
        f"has_specific_time: {str(ev.has_specific_time).lower()}",
    ]
    if ev.start_time:
        lines.append(f"start_time: {ev.start_time}")
    if ev.end_time:
        lines.append(f"end_time: {ev.end_time}")
    if ev.date_mentioned:
        lines.append(f"date_mentioned: {ev.date_mentioned}")
    if ev.location:
        lines.append(f"location: {ev.location}")
    if ev.attendees:
        lines.append(f"attendees: {', '.join(ev.attendees)}")
    if ev.description:
        lines.append(f"description: {ev.description}")
    lines.append(f"is_recurring: {str(ev.is_recurring).lower()}")
    if ev.recurrence_pattern:
        lines.append(f"recurrence_pattern: {ev.recurrence_pattern}")
    if ev.next_occurrence:
        lines.append(f"next_occurrence: {ev.next_occurrence}")
    lines.append(f"extracted_at: {extracted_at}")
    return "\n".join(lines)


def _conflict_to_md(c: dict) -> str:
    """Serialise a conflict dict to a meetings.md record block."""
    lines = [
        f"conflict_id: {c['conflict_id']}",
        f"detected_at: {c['detected_at']}",
        f"severity: {c['severity']}",
        f"conflict_type: {c['conflict_type']}",
        "",
        "event_1:",
        f"  id: {c['ev1_id']}",
        f"  title: {c['ev1_title']}",
        f"  time: {c['ev1_time']}",
        "",
        "event_2:",
        f"  id: {c['ev2_id']}",
        f"  title: {c['ev2_title']}",
        f"  time: {c['ev2_time']}",
        "",
        "conflict_details:",
    ]
    if c["overlap_minutes"] is not None:
        lines.append(f"  overlap_duration: {c['overlap_minutes']} minutes")
    if c["buffer_used"] is not None:
        lines.append(
            f"  buffer_applied: {c['buffer_used']} min before/after each event"
        )
    lines.append(f"  reason: {c['reason']}")
    lines.append("")
    lines.append(f"notified_telegram: {str(c['notified_telegram']).lower()}")
    if c["notified_at"]:
        lines.append(f"notified_at: {c['notified_at']}")
    return "\n".join(lines)


def _parse_event_ids_from_memory(content: str) -> set[str]:
    """Extract all event_ids from the events-pending section."""
    ids: set[str] = set()
    for m in re.finditer(r"^event_id:\s*(.+)$", content, re.MULTILINE):
        ids.add(m.group(1).strip())
    return ids


def _parse_conflict_ids_from_memory(content: str) -> set[str]:
    """Extract all conflict_ids from the conflicts-detected section."""
    ids: set[str] = set()
    for m in re.finditer(r"^conflict_id:\s*(.+)$", content, re.MULTILINE):
        ids.add(m.group(1).strip())
    return ids


def _read_section(content: str, key: str) -> str:
    """Return the text body of a ## key section (empty string if absent)."""
    pattern = re.compile(
        rf"^## {re.escape(key)}\s*\n(.*?)(?=^## |\Z)",
        re.MULTILINE | re.DOTALL,
    )
    m = pattern.search(content)
    return m.group(1).strip() if m else ""


def _remove_expired_events(section_body: str, now: datetime) -> tuple[str, int]:
    """
    Remove event records whose start_time or date_mentioned is in the past.

    Returns (cleaned_body, removed_count).
    """
    records = [r.strip() for r in section_body.split("---") if r.strip()]
    kept: list[str] = []
    removed = 0

    for rec in records:
        keep = True

        # Check start_time
        m = re.search(r"^start_time:\s*(.+)$", rec, re.MULTILINE)
        if m:
            dt = _parse_iso(m.group(1).strip())
            if dt and _ensure_utc(dt) < _ensure_utc(now):
                keep = False

        # Check date_mentioned (heuristic: look for YYYY-MM-DD pattern inside)
        if keep:
            m2 = re.search(r"date_mentioned:.*?(\d{4}-\d{2}-\d{2})", rec)
            if m2:
                try:
                    event_date = datetime.strptime(m2.group(1), "%Y-%m-%d").replace(
                        tzinfo=timezone.utc
                    )
                    if event_date.date() < _ensure_utc(now).date():
                        keep = False
                except ValueError:
                    pass

        if keep:
            kept.append(rec)
        else:
            removed += 1

    return ("\n" + _RECORD_SEP + "\n").join(kept), removed


def _rebuild_meetings_md(
    sections: dict[str, str],
) -> str:
    """Rebuild the full meetings.md content from section bodies."""
    parts: list[str] = []
    order = [
        "last-check-timestamp",
        "events-pending",
        "conflicts-detected",
        "notified-conflict-ids",
    ]
    for key in order:
        body = sections.get(key, "")
        parts.append(f"## {key}\n\n{body}\n")
    return "\n".join(parts)


# ===========================================================================
# Telegram Notification
# ===========================================================================


def _escape_html(text: str) -> str:
    """Escape user-controlled text for Telegram HTML parse_mode."""
    if not text:
        return ""
    text = html.unescape(str(text))
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _format_conflict_telegram(c: dict) -> str:
    """Format a conflict dict as a Telegram HTML notification."""
    esc = _escape_html
    severity_emoji = {"high": "🚨", "medium": "⚠️", "low": "ℹ️"}
    emoji = severity_emoji.get(c["severity"], "📅")
    conflict_type_label = c["conflict_type"].replace("_", " ").title()

    parts = [
        f"<b>{emoji} SCHEDULE CONFLICT DETECTED</b>",
        "",
        f"<b>Severity:</b> {esc(c['severity'].upper())}",
        f"<b>Type:</b> {esc(conflict_type_label)}",
        "",
        "<b>Event 1 (From Email):</b>",
        f"  • {esc(c['ev1_title'])}",
        f"  • Time: {esc(c['ev1_time'])}",
        "",
        "<b>Event 2 (Existing Calendar):</b>",
        f"  • {esc(c['ev2_title'])}",
        f"  • Time: {esc(c['ev2_time'])}",
        "",
        f"<b>Conflict:</b> {esc(c['reason'])}",
        "",
        f"<b>Conflict ID:</b> <code>{esc(c['conflict_id'])}</code>",
    ]
    return "\n".join(parts)


def _send_telegram(message: str) -> bool:
    """Send a Telegram notification via TelegramBotNotifier. Returns True on success."""
    try:
        sys.path.insert(0, str(PROJECT_ROOT))
        from tools.telegram_bot import TelegramBotNotifier

        notifier = TelegramBotNotifier()
        result = notifier.telegram_send_text_message(message, parse_mode="HTML")
        return "successfully" in result.lower()
    except Exception as exc:
        _log(f"WARNING: Telegram send failed: {exc}")
        return False


# ===========================================================================
# Main
# ===========================================================================


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Detect schedule events in today's emails and flag conflicts "
            "with existing Google Calendar events."
        )
    )
    parser.add_argument(
        "--days-back",
        type=int,
        default=1,
        help="Fallback look-back window (days) if no last-check-timestamp exists (default: 1)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Extract and detect but do NOT write to memory or send Telegram notifications",
    )
    args = parser.parse_args()

    _log("=== detect_schedule_conflicts.py starting ===")
    _log(f"Buffer: {_BUFFER_MINUTES} min | dry_run: {args.dry_run}")

    # ------------------------------------------------------------------
    # 0. Initialise
    # ------------------------------------------------------------------
    data_dir = PROJECT_ROOT / "data"
    data_dir.mkdir(parents=True, exist_ok=True)

    memory = Memory(memory_file=str(MEETINGS_MEMORY_FILE))
    now = _utc_now()

    # ------------------------------------------------------------------
    # 1. Read last-check-timestamp
    # ------------------------------------------------------------------
    _log("Step 1: Reading last-check-timestamp from meetings.md ...")
    raw = memory.read_memory("last-check-timestamp")

    if "not found" in raw.lower():
        last_check = now - timedelta(days=args.days_back)
        _log(f"  First run – checking last {args.days_back} day(s)")
    else:
        # memory.read_memory returns "Memory: key\n\n<content>"
        content_lines = raw.split("\n")
        ts_line = next(
            (
                line.strip()
                for line in content_lines
                if line.strip() and not line.startswith("Memory:")
            ),
            None,
        )
        if ts_line:
            try:
                last_check = datetime.fromisoformat(ts_line)
                _log(f"  Last check: {last_check.isoformat()}")
            except ValueError:
                last_check = now - timedelta(days=args.days_back)
                _log(
                    f"  Invalid stored timestamp – falling back to {args.days_back} day(s)"
                )
        else:
            last_check = now - timedelta(days=args.days_back)

    # ------------------------------------------------------------------
    # 2. Fetch new inbox emails since last check
    # ------------------------------------------------------------------
    _log(f"Step 2: Fetching Gmail inbox emails after {last_check.isoformat()} ...")
    try:
        new_emails = _fetch_emails_since(last_check, max_results=200)
    except Exception as exc:
        _log(f"ERROR: Gmail fetch failed: {exc}")
        return 1

    _log(f"  Found {len(new_emails)} new email(s)")

    if not new_emails:
        if not args.dry_run:
            memory.write_memory("last-check-timestamp", now.isoformat())
        _log("No new emails – exiting.")
        return 0

    # ------------------------------------------------------------------
    # 3. LLM  – extract schedule events
    # ------------------------------------------------------------------
    _log(f"Step 3: Extracting schedule events via LLM ({MODEL}) ...")
    extracted: list[ExtractedEvent] = _extract_events_with_llm(new_emails)
    _log(f"  Extracted {len(extracted)} event(s) from emails")

    if not extracted:
        if not args.dry_run:
            memory.write_memory("last-check-timestamp", now.isoformat())
        _log("No schedule events found in emails – exiting.")
        return 0

    # ------------------------------------------------------------------
    # 4. Determine dynamic calendar query window
    #    From today to the latest start_time found among extracted events
    # ------------------------------------------------------------------
    _log("Step 4: Determining calendar query window ...")
    cal_time_min = now
    cal_time_max = now + timedelta(days=7)  # baseline fallback

    for ev in extracted:
        t = _parse_iso(ev.start_time) or _parse_iso(ev.next_occurrence)
        if t:
            t_utc = _ensure_utc(t)
            if t_utc > cal_time_max:
                cal_time_max = t_utc

    _log(f"  Calendar window: {cal_time_min.date()} → {cal_time_max.date()}")

    # ------------------------------------------------------------------
    # 5. Fetch Google Calendar events
    # ------------------------------------------------------------------
    _log("Step 5: Fetching Google Calendar events ...")
    try:
        cal_events = _fetch_calendar_events(cal_time_min, cal_time_max)
        _log(f"  Found {len(cal_events)} calendar event(s)")
    except Exception as exc:
        _log(f"WARNING: Calendar fetch failed: {exc}")
        _log("  Proceeding without calendar data (conflict detection limited)")
        cal_events = []

    # ------------------------------------------------------------------
    # 6. Detect conflicts
    # ------------------------------------------------------------------
    _log(f"Step 6: Detecting conflicts (buffer={_BUFFER_MINUTES} min) ...")
    conflicts = _detect_conflicts(extracted, cal_events, _BUFFER_MINUTES, now)
    _log(f"  Detected {len(conflicts)} conflict(s)")

    if args.dry_run:
        _log("DRY RUN – skipping memory writes and Telegram notifications")
        _log("  Extracted events:")
        for ev in extracted:
            _log(
                f"    [{ev.has_specific_time}] {ev.title} | {ev.start_time or ev.date_mentioned}"
            )
        _log("  Conflicts:")
        for c in conflicts:
            _log(f"    [{c['severity']}] {c['conflict_type']}: {c['reason']}")
        return 0

    # ------------------------------------------------------------------
    # 7. Update meetings.md
    # ------------------------------------------------------------------
    _log("Step 7: Updating meetings.md ...")

    # Read existing file content
    meetings_content = ""
    if MEETINGS_MEMORY_FILE.exists():
        meetings_content = MEETINGS_MEMORY_FILE.read_text(encoding="utf-8")

    # 7a. events-pending – clean expired, then append new
    events_section = _read_section(meetings_content, "events-pending")
    events_section, removed = _remove_expired_events(events_section, now)
    if removed:
        _log(f"  Removed {removed} expired event(s) from events-pending")

    existing_event_ids = _parse_event_ids_from_memory(events_section)
    extracted_at = now.isoformat()
    new_event_blocks: list[str] = []

    for ev in extracted:
        ev_id = f"email_{ev.source_email_id}"
        if ev_id not in existing_event_ids:
            new_event_blocks.append(_event_to_md(ev, extracted_at))

    if new_event_blocks:
        addition = ("\n" + _RECORD_SEP + "\n").join(new_event_blocks)
        if events_section:
            events_section = events_section + "\n" + _RECORD_SEP + "\n" + addition
        else:
            events_section = addition
    _log(f"  events-pending: +{len(new_event_blocks)} new event(s) added")

    # 7b. conflicts-detected – append only new conflicts
    conflicts_section = _read_section(meetings_content, "conflicts-detected")
    existing_conflict_ids = _parse_conflict_ids_from_memory(conflicts_section)
    new_conflict_blocks: list[str] = []

    for c in conflicts:
        if c["conflict_id"] not in existing_conflict_ids:
            new_conflict_blocks.append(_conflict_to_md(c))

    if new_conflict_blocks:
        addition = ("\n" + _RECORD_SEP + "\n").join(new_conflict_blocks)
        if conflicts_section:
            conflicts_section = conflicts_section + "\n" + _RECORD_SEP + "\n" + addition
        else:
            conflicts_section = addition
    _log(f"  conflicts-detected: +{len(new_conflict_blocks)} new conflict(s) added")

    # 7c. notified-conflict-ids – read existing set
    notified_section = _read_section(meetings_content, "notified-conflict-ids")
    notified_ids: set[str] = {
        line.strip() for line in notified_section.splitlines() if line.strip()
    }

    # ------------------------------------------------------------------
    # 8. Send Telegram for new conflicts
    # ------------------------------------------------------------------
    _log("Step 8: Sending Telegram notifications ...")
    newly_notified: list[str] = []

    for c in conflicts:
        if c["conflict_id"] in notified_ids:
            continue  # already notified
        msg = _format_conflict_telegram(c)
        success = _send_telegram(msg)
        if success:
            _log(f"  ✓ Notified: {c['conflict_id']} ({c['severity']})")
            c["notified_telegram"] = True
            c["notified_at"] = _utc_now().isoformat()
            notified_ids.add(c["conflict_id"])
            newly_notified.append(c["conflict_id"])

            # Rebuild the block in conflicts_section with updated notified fields
            conflicts_section = conflicts_section.replace(
                f"notified_telegram: false",
                f"notified_telegram: true",
                1,
            )
        else:
            _log(f"  ✗ Notification failed for {c['conflict_id']}")

    _log(f"  Sent {len(newly_notified)} Telegram notification(s)")

    # ------------------------------------------------------------------
    # 9. Write all sections back to meetings.md
    # ------------------------------------------------------------------
    sections = {
        "last-check-timestamp": now.isoformat(),
        "events-pending": events_section,
        "conflicts-detected": conflicts_section,
        "notified-conflict-ids": "\n".join(sorted(notified_ids)),
    }
    new_content = _rebuild_meetings_md(sections)
    MEETINGS_MEMORY_FILE.write_text(new_content, encoding="utf-8")
    _log(f"  Wrote meetings.md ({len(new_content)} bytes)")

    _log("=== detect_schedule_conflicts.py complete ===")
    return 0


if __name__ == "__main__":
    sys.exit(main())
