"""Meeting summary tool for email-agent.

Reads data/meetings.md (written by cron/detect_schedule_conflicts.py) and
returns a formatted schedule report:
- Brief mode (no conflicts): statistics + next 3 upcoming events
- Detailed mode (conflicts exist): all conflicts grouped by severity + full event list
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _extract_key_block(memory_text: str, key: str) -> str:
    """Extract the markdown block under `## key` until the next `##` heading."""
    lines = memory_text.splitlines()
    header = f"## {key}"
    start_idx = -1
    for i, line in enumerate(lines):
        if line.strip() == header:
            start_idx = i + 1
            break
    if start_idx == -1:
        return ""

    block: list[str] = []
    for i in range(start_idx, len(lines)):
        line = lines[i]
        if i > start_idx and line.startswith("## "):
            break
        block.append(line)
    return "\n".join(block).strip()


def _parse_iso(dt_str: Optional[str]) -> Optional[datetime]:
    """Parse an ISO 8601 string; return None on failure."""
    if not dt_str:
        return None
    try:
        s = dt_str.strip()
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        return datetime.fromisoformat(s)
    except (ValueError, TypeError):
        return None


def _ensure_utc(dt: datetime) -> datetime:
    """Attach UTC if the datetime is naive."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _fmt_dt(dt_str: Optional[str]) -> str:
    """Format ISO datetime to human-readable 'Apr 06 14:00'; fall back to raw string."""
    dt = _parse_iso(dt_str)
    if dt is None:
        return dt_str or ""
    return dt.strftime("%b %d %H:%M")


def _fmt_timestamp(dt_str: Optional[str]) -> str:
    """Format ISO timestamp as 'YYYY-MM-DD HH:MM UTC'."""
    dt = _parse_iso(dt_str)
    if dt is None:
        return dt_str or "unknown"
    dt = _ensure_utc(dt)
    return dt.strftime("%Y-%m-%d %H:%M UTC")


def _parse_events_json(block: str) -> tuple[list[dict], str]:
    """
    Parse the events-pending block.

    The block may be:
    - Pure JSON array  → parse directly
    - YAML-like records separated by '---' lines  → collect start_time fields

    Returns (events_list, error_message).  On success error_message is "".
    """
    stripped = block.strip()
    if not stripped:
        return [], ""

    # Try direct JSON first
    if stripped.startswith("["):
        try:
            return json.loads(stripped), ""
        except json.JSONDecodeError as exc:
            return [], f"JSON parse error in events-pending: {exc}"

    # The cron script writes YAML-like markdown blocks separated by '---'.
    # Extract enough information for the summary (id, title, start_time).
    events: list[dict] = []
    for record in stripped.split("\n---\n"):
        record = record.strip()
        if not record:
            continue
        ev: dict = {}
        for line in record.splitlines():
            line = line.strip()
            for field in (
                "id",
                "title",
                "start_time",
                "end_time",
                "date_mentioned",
                "has_specific_time",
                "source_email_id",
            ):
                prefix = f"{field}:"
                if line.startswith(prefix):
                    ev[field] = line[len(prefix) :].strip()
                    break
        if ev:
            events.append(ev)
    return events, ""


def _parse_conflicts_json(block: str) -> tuple[list[dict], str]:
    """
    Parse the conflicts-detected block.

    Same dual-format handling as _parse_events_json.
    Returns (conflicts_list, error_message).
    """
    stripped = block.strip()
    if not stripped:
        return [], ""

    if stripped.startswith("["):
        try:
            return json.loads(stripped), ""
        except json.JSONDecodeError as exc:
            return [], f"JSON parse error in conflicts-detected: {exc}"

    conflicts: list[dict] = []
    for record in stripped.split("\n---\n"):
        record = record.strip()
        if not record:
            continue
        c: dict = {}
        for line in record.splitlines():
            line = line.strip()
            for field in (
                "conflict_id",
                "severity",
                "conflict_type",
                "reason",
                "ev1_title",
                "ev1_time",
                "ev2_title",
                "ev2_time",
                "ev1_id",
                "ev2_id",
                "detected_at",
            ):
                prefix = f"{field}:"
                if line.startswith(prefix):
                    c[field] = line[len(prefix) :].strip()
                    break
        if c:
            conflicts.append(c)
    return conflicts, ""


def _filter_future_events(events: list[dict]) -> list[dict]:
    """Return only events whose start_time is in the future (UTC)."""
    now = datetime.now(timezone.utc)
    future: list[dict] = []
    for ev in events:
        raw = ev.get("start_time") or ev.get("time")
        dt = _parse_iso(raw)
        if dt is None:
            # date-only or unparseable → include (can't be sure it's past)
            future.append(ev)
            continue
        if _ensure_utc(dt) > now:
            future.append(ev)
    return future


def _sort_key_for_event(ev: dict) -> str:
    """Sort key: ISO start_time or empty string (sorts last)."""
    return ev.get("start_time") or ev.get("time") or ""


def _sort_key_for_conflict(c: dict) -> str:
    """Sort key: ev1_time string."""
    return c.get("ev1_time") or ""


# ---------------------------------------------------------------------------
# Public tool function
# ---------------------------------------------------------------------------

_SEVERITY_LABELS = {
    "high": "🔴 High Severity",
    "medium": "🟡 Medium Severity",
    "low": "🔵 Low Severity",
}
_SEVERITY_ORDER = ["high", "medium", "low"]


def meeting_summary() -> str:
    """Show a schedule report: upcoming events extracted from emails and any detected conflicts.

    Reads from data/meetings.md (written independently by
    cron/detect_schedule_conflicts.py).  Output is adaptive:
    - No conflicts → brief summary (stats + next 3 events)
    - Conflicts exist → detailed report (grouped by severity + full event list)

    Returns:
        Formatted markdown report string.
    """
    memory_file = Path("data/meetings.md")
    if not memory_file.exists():
        return (
            "No schedule data found yet.\n"
            "The schedule conflict detector has not run yet.\n"
            "Start it with: `python cron/detect_schedule_conflicts.py`"
        )

    try:
        memory_text = memory_file.read_text(encoding="utf-8")
    except OSError as exc:
        return f"Error reading meetings.md: {exc}"

    # ---- last-check-timestamp ----
    ts_block = _extract_key_block(memory_text, "last-check-timestamp")
    last_check = _fmt_timestamp(ts_block.strip() if ts_block else None)

    # ---- events-pending ----
    events_block = _extract_key_block(memory_text, "events-pending")
    events, ev_err = _parse_events_json(events_block)
    if ev_err:
        return f"Error parsing events: {ev_err}"

    events = _filter_future_events(events)
    events.sort(key=_sort_key_for_event)

    # ---- conflicts-detected ----
    conflicts_block = _extract_key_block(memory_text, "conflicts-detected")
    conflicts, cf_err = _parse_conflicts_json(conflicts_block)
    if cf_err:
        return f"Error parsing conflicts: {cf_err}"

    conflicts.sort(key=_sort_key_for_conflict)

    # =========================================================
    # Build report header
    # =========================================================
    lines: list[str] = [
        f"# Schedule Summary  (Last checked: {last_check})",
        "",
        f"📅  Upcoming events from emails: **{len(events)}**",
        f"⚠️   Detected conflicts:          **{len(conflicts)}**",
        "",
    ]

    # =========================================================
    # Case 1: no events at all
    # =========================================================
    if not events and not conflicts:
        lines.append("No upcoming events extracted from emails yet.")
        lines.append(
            "\nRun `python cron/detect_schedule_conflicts.py` to scan your inbox."
        )
        return "\n".join(lines)

    # =========================================================
    # Case 2: conflicts exist — DETAILED mode
    # =========================================================
    if conflicts:
        # Group by severity
        grouped: dict[str, list[dict]] = {s: [] for s in _SEVERITY_ORDER}
        for c in conflicts:
            sev = c.get("severity", "low")
            grouped.setdefault(sev, []).append(c)

        for severity in _SEVERITY_ORDER:
            group = grouped.get(severity, [])
            if not group:
                continue
            label = _SEVERITY_LABELS.get(severity, f"⬜ {severity.title()}")
            lines.append(f"## {label} Conflicts")
            lines.append("")
            for c in group:
                ev1_title = c.get("ev1_title", "Untitled")
                ev1_time = _fmt_dt(c.get("ev1_time"))
                ev2_title = c.get("ev2_title", "Untitled")
                ev2_time = _fmt_dt(c.get("ev2_time"))
                conflict_type = c.get("conflict_type", "unknown").replace("_", " ")
                reason = c.get("reason", "")

                lines.append(
                    f"- **[{ev1_time}] {ev1_title}**  →  conflicts with  **{ev2_title}**"
                )
                lines.append(f"  • Type:   {conflict_type}")
                lines.append(f"  • Reason: {reason}")
                if ev2_time:
                    lines.append(f"  • Calendar event time: {ev2_time}")
                lines.append("")

        # Full upcoming event list with conflict markers
        # Build a set of event IDs that appear in any conflict
        conflicted_ids: set[str] = set()
        for c in conflicts:
            for field in ("ev1_id", "ev2_id"):
                val = c.get(field)
                if val:
                    conflicted_ids.add(val)
        # Also match by title (fallback when IDs differ in format)
        conflicted_titles: set[str] = set()
        for c in conflicts:
            conflicted_titles.add(c.get("ev1_title", "").lower())

        lines.append("## 📌 All Upcoming Events")
        lines.append("")
        if not events:
            lines.append("_(No event details stored — run the detector again.)_")
        else:
            for idx, ev in enumerate(events, 1):
                ev_time = _fmt_dt(ev.get("start_time") or ev.get("time"))
                ev_title = ev.get("title", "Untitled")
                ev_id = ev.get("id") or ev.get("source_email_id") or ""
                has_conflict = (
                    ev_id in conflicted_ids or ev_title.lower() in conflicted_titles
                )
                marker = "  ⚠️" if has_conflict else ""
                lines.append(f"{idx}. [{ev_time}]  {ev_title}{marker}")

        return "\n".join(lines)

    # =========================================================
    # Case 3: no conflicts — BRIEF mode
    # =========================================================
    lines.append("✅  No schedule conflicts detected. All clear!")
    lines.append("")
    lines.append("## 📌 Upcoming Events")
    lines.append("")
    for idx, ev in enumerate(events, 1):
        ev_time = _fmt_dt(ev.get("start_time") or ev.get("time"))
        ev_title = ev.get("title", "Untitled")
        lines.append(f"{idx}. [{ev_time}]  {ev_title}")

    return "\n".join(lines)
