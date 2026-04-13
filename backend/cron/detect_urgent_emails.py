"""
Urgent Email Detection Script

Purpose:
- Fetch emails directly from Gmail API (since last check)
- Detect urgent emails using LLM (batch processing)
- Store results in memory.md using standard keys
- Send Telegram notifications for new urgent emails
- Prevent duplicate notifications

Usage:
    python cron/detect_urgent_emails.py
    python cron/detect_urgent_emails.py --days-back 7 --max-log-entries 100
    python cron/detect_urgent_emails.py --generate-weekly
    python cron/detect_urgent_emails.py --dry-run
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Optional

from pydantic import BaseModel

# Add project root to path for imports
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from connectonion import Memory  # noqa: E402
from connectonion.llm_do import llm_do  # noqa: E402
from tools.telegram_bot import TelegramBotNotifier  # noqa: E402

AUTOMATED_SENDER_TOKENS = (
    "noreply",
    "no-reply",
    "no_reply",
    "newsletter",
    "marketing",
    "promotions",
    "info@",
    "system@",
    "donotreply",
    "auto@",
    "unsubscribe",
)


# ============================================================================
# Pydantic Models for LLM Structured Output
# ============================================================================


class UrgentEmailItem(BaseModel):
    """Single email urgency detection result."""

    email_id: str
    is_urgent: bool
    urgency_score: int  # 0-10
    reasons: list[str]
    category: str  # "high" / "medium" / "low"


class UrgentEmailBatch(BaseModel):
    """Batch urgency detection results."""

    results: list[UrgentEmailItem]


# ============================================================================
# Helper Functions
# ============================================================================


def _log(message: str) -> None:
    """Print timestamped log message."""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{timestamp}] {message}", flush=True)


def _parse_email_date(date_str: str) -> Optional[datetime]:
    """Parse email date string to datetime with timezone.

    Supports multiple formats:
    - RFC 2822: "Tue, 24 Mar 2026 01:50:51 GMT"
    - ISO 8601: "2026-03-24T01:50:51+00:00"
    """
    if not date_str:
        return None

    try:
        # Try RFC 2822 format first (standard email header format)
        return parsedate_to_datetime(date_str)
    except (ValueError, TypeError):
        pass

    try:
        # Try ISO 8601 format
        return datetime.fromisoformat(date_str.replace("Z", "+00:00"))
    except (ValueError, TypeError):
        pass

    _log(f"WARNING: Could not parse date: {date_str}")
    return None


def _extract_email_candidates(text: str) -> list[str]:
    """Extract email addresses from raw text like 'Name <a@b.com>'."""
    if not text:
        return []
    return [
        m.lower()
        for m in re.findall(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", text)
    ]


def _load_self_emails_from_env() -> set[str]:
    """Load likely self email identities from environment variables."""
    candidates: set[str] = set()
    keys = (
        "GMAIL_ADDRESS",
        "GOOGLE_EMAIL",
    )
    for key in keys:
        raw = os.getenv(key, "")
        if not raw:
            continue
        # Allow comma/semicolon/space separated values
        for part in re.split(r"[,\s;]+", raw.strip()):
            if "@" in part:
                for item in _extract_email_candidates(part):
                    candidates.add(item)
    return candidates


def _is_automated_sender(from_email: str) -> bool:
    """Return True if sender looks automated/marketing/newsletter."""
    sender = from_email.lower()
    return any(token in sender for token in AUTOMATED_SENDER_TOKENS)


def _filter_emails_for_urgency(
    emails: list[dict], self_emails: set[str]
) -> tuple[list[dict], dict]:
    """Filter out self-sent and automated sender emails before LLM."""
    kept: list[dict] = []
    excluded_self = 0
    excluded_automated = 0

    for email in emails:
        sender_raw = email.get("from_email", "")
        sender_candidates = _extract_email_candidates(sender_raw)

        # If sender matches any known self identity, skip.
        if self_emails and any(sender in self_emails for sender in sender_candidates):
            excluded_self += 1
            continue

        # Skip newsletter/system/automation senders by sender string token match.
        if _is_automated_sender(sender_raw):
            excluded_automated += 1
            continue

        kept.append(email)

    stats = {
        "excluded_self": excluded_self,
        "excluded_automated": excluded_automated,
    }
    return kept, stats


def _fetch_emails_from_gmail(
    after_timestamp: datetime, max_results: int = 500
) -> list[dict]:
    """Fetch emails directly from Gmail API after given timestamp.

    Args:
        after_timestamp: Only fetch emails after this time
        max_results: Maximum number of emails to fetch

    Returns:
        List of email dicts with keys: id, thread_id, from_email, to_email,
        subject, date, snippet, parsed_date
    """
    from connectonion import Gmail

    gmail = Gmail()
    service = gmail._get_service()

    # Build query - Gmail uses YYYY/MM/DD format
    after_date = after_timestamp.strftime("%Y/%m/%d")
    query = f"after:{after_date}"

    # Fetch message IDs with pagination
    messages = []
    page_token = None
    while len(messages) < max_results:
        results = (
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

        batch = results.get("messages", [])
        if not batch:
            break
        messages.extend(batch)
        page_token = results.get("nextPageToken")
        if not page_token:
            break

    if not messages:
        return []

    # Fetch metadata for each message
    emails = []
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

            # Only include emails actually after the timestamp
            if parsed_date and parsed_date > after_timestamp:
                emails.append(
                    {
                        "id": msg["id"],
                        "thread_id": message.get("threadId", ""),
                        "from_email": headers.get("From", ""),
                        "to_email": headers.get("To", ""),
                        "subject": headers.get("Subject", ""),
                        "date": headers.get("Date", ""),
                        "snippet": message.get("snippet", ""),
                        "parsed_date": parsed_date,
                    }
                )
        except Exception as exc:
            _log(f"WARNING: Failed to fetch message {msg['id']}: {exc}")
            continue

    # Sort by date ascending (oldest first)
    emails.sort(key=lambda e: e["parsed_date"])
    return emails


def _utc_now_line(now: Optional[datetime] = None) -> str:
    """Single-line UTC timestamp for LLM relative-date math (e.g. 'this Friday')."""
    t = datetime.now(timezone.utc) if now is None else now
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    else:
        t = t.astimezone(timezone.utc)
    weekday = t.strftime("%A")
    h12 = t.hour % 12 or 12
    am_pm = "AM" if t.hour < 12 else "PM"
    return f"{t.strftime('%Y-%m-%d')} {weekday} {h12}:{t.minute:02d} {am_pm} UTC"


def _format_emails_for_llm(
    emails: list[dict], rules: dict, now: Optional[datetime] = None
) -> str:
    """Format emails and rules for LLM input.

    The first block is always === CURRENT TIME === (UTC) so the model can compute
    days until "this Friday", "tomorrow", etc. ConnectOnion does not substitute
    {{CURRENT_TIME}} in the system prompt file; time must live in this user message.

    Args:
        emails: List of email dicts
        rules: Dict with keys: sender_importance, user_overrides
        now: Optional anchor time (UTC); defaults to now

    Returns:
        Formatted string for LLM
    """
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
        lines.append(f"  Snippet: {email['snippet']}")
        lines.append("")

    lines.append("\n=== ANALYSIS RULES ===\n")

    lines.append("Sender Importance:")
    lines.append(rules.get("sender_importance", "(No sender priorities defined yet)"))
    lines.append("")

    lines.append("User Urgency Overrides:")
    lines.append(rules.get("user_overrides", "(No custom overrides defined yet)"))
    lines.append("")

    return "\n".join(lines)


import html


def _escape_telegram_html(text: str) -> str:
    """Escape user-controlled text for Telegram HTML parse_mode.

    Handles double-escaping: first decodes HTML entities (e.g., &#39; → '),
    then escapes Telegram special characters.
    """
    if not text:
        return ""
    # Step 1: Decode HTML entities (Gmail API returns HTML-encoded text)
    text = html.unescape(str(text))
    # Step 2: Escape Telegram special characters
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _format_telegram_alert(email: dict, urgency_item: UrgentEmailItem) -> str:
    """Format urgent email alert for Telegram (HTML, use with parse_mode=HTML).

    Args:
        email: Email dict
        urgency_item: Urgency detection result

    Returns:
        HTML string for Telegram sendMessage
    """
    esc = _escape_telegram_html
    snippet = email.get("snippet") or ""
    preview = snippet[:200] + ("..." if len(snippet) > 200 else "")
    reasons_block = "\n".join(f"• {esc(r)}" for r in urgency_item.reasons) or "• (none)"

    parts = [
        "<b>🚨 URGENT EMAIL DETECTED</b>",
        "",
        f"<b>From:</b> {esc(email.get('from_email', ''))}",
        f"<b>Subject:</b> {esc(email.get('subject', ''))}",
        f"<b>Date:</b> {esc(email.get('date', ''))}",
        "",
        f"<b>Urgency Score:</b> {urgency_item.urgency_score}/10",
        f"<b>Category:</b> {esc(urgency_item.category.upper())}",
        "",
        "<b>Reasons:</b>",
        reasons_block,
        "",
        "<b>Preview:</b>",
        esc(preview),
        "",
        f"<b>Email ID:</b> <code>{esc(email.get('id', ''))}</code>",
    ]
    return "\n".join(parts)


def _format_weekly_summary_telegram(key: str, summary_md: str) -> str:
    """Format weekly summary notification for Telegram (HTML)."""
    esc = _escape_telegram_html
    # Keep message under Telegram limits and readable.
    preview = (summary_md or "").strip()
    if len(preview) > 2800:
        preview = preview[:2800] + "\n...(truncated)"

    return "\n".join(
        [
            "<b>📊 WEEKLY URGENT EMAIL SUMMARY</b>",
            "",
            f"<b>Memory Key:</b> <code>{esc(key)}</code>",
            "",
            "<b>Summary Preview:</b>",
            f"<pre>{esc(preview)}</pre>",
        ]
    )


def _extract_sender_email(from_email: str) -> str:
    """Extract email address from 'Name <email>' format."""
    import re

    matches = re.findall(r"[\w.+-]+@[\w.-]+\.\w+", from_email)
    return matches[0].lower() if matches else from_email.lower()


def _get_sender_role(sender_email: str, contact_roles: dict) -> str:
    """Get sender role from contact-roles mapping.

    Args:
        sender_email: Email address
        contact_roles: Dict mapping email -> role string

    Returns:
        Role string or empty if not found
    """
    return contact_roles.get(sender_email.lower(), "")


def _generate_weekly_summary(
    log_content: str, year: int, week: int, memory: Memory
) -> str:
    """Generate weekly summary from urgent log with enhanced statistics.

    Args:
        log_content: Content of urgent-log-recent
        year: Year number
        week: ISO week number
        memory: Memory instance for reading contact-roles and last week stats

    Returns:
        Markdown formatted weekly summary with stats and action items
    """
    lines = [
        f"# Weekly Urgent Email Summary - {year} Week {week}",
        "",
        f"**Generated:** {datetime.now(timezone.utc).isoformat()}",
        "",
    ]

    # Load contact roles
    contact_roles_raw = memory.read_memory("contact-roles")
    contact_roles = {}
    if "not found" not in contact_roles_raw.lower():
        # Parse format: email: Role | Title
        for line in contact_roles_raw.split("\n"):
            line = line.strip()
            if (
                ":" in line
                and not line.startswith("Memory:")
                and not line.startswith("##")
            ):
                parts = line.split(":", 1)
                if len(parts) == 2:
                    email = parts[0].strip().lower()
                    role = parts[1].strip()
                    contact_roles[email] = role

    # Parse log entries for this week
    entries = []
    reason_stats = {}
    sender_stats = {}

    for line in log_content.split("\n"):
        line = line.strip()
        if not line or "|" not in line:
            continue

        parts = line.split("|")
        if len(parts) < 3:
            continue

        timestamp_str = parts[0].strip()
        try:
            entry_dt = datetime.fromisoformat(timestamp_str)
            entry_year, entry_week, _ = entry_dt.isocalendar()
            if entry_year == year and entry_week == week:
                reason = parts[1].strip()
                snippet = parts[2].strip()

                entries.append(
                    {
                        "timestamp": entry_dt,
                        "reason": reason,
                        "snippet": snippet,
                    }
                )

                # Count reason types
                reason_lower = reason.lower()
                if "deadline" in reason_lower or "due" in reason_lower:
                    reason_stats["Deadline / Due Date"] = (
                        reason_stats.get("Deadline / Due Date", 0) + 1
                    )
                elif "asap" in reason_lower or "urgent" in reason_lower:
                    reason_stats["ASAP / Urgent"] = (
                        reason_stats.get("ASAP / Urgent", 0) + 1
                    )
                elif (
                    "payment" in reason_lower
                    or "finance" in reason_lower
                    or "invoice" in reason_lower
                ):
                    reason_stats["Payment / Finance"] = (
                        reason_stats.get("Payment / Finance", 0) + 1
                    )
                elif "meeting" in reason_lower:
                    reason_stats["Meeting Request"] = (
                        reason_stats.get("Meeting Request", 0) + 1
                    )
                else:
                    reason_stats["Other"] = reason_stats.get("Other", 0) + 1

                # Count sender roles (extract from reason if contains parentheses)
                if "(" in reason and ")" in reason:
                    role_match = reason[reason.find("(") + 1 : reason.find(")")]
                    sender_stats[role_match] = sender_stats.get(role_match, 0) + 1

        except (ValueError, IndexError):
            continue

    if not entries:
        lines.append("No urgent emails detected this week.")
        return "\n".join(lines)

    # Read last week's stats for comparison
    last_week = week - 1
    last_year = year
    if last_week < 1:
        last_week = 52
        last_year = year - 1

    last_week_key = f"weekly-stats-{last_year}-w{last_week:02d}"
    last_week_raw = memory.read_memory(last_week_key)
    last_week_count = 0

    if "not found" not in last_week_raw.lower():
        # Try to extract count from "Total Urgent Emails: X"
        import re

        match = re.search(r"Total Urgent Emails:\*\*\s*(\d+)", last_week_raw)
        if match:
            last_week_count = int(match.group(1))

    # Summary section with comparison
    lines.append("## Summary")
    lines.append(f"- **Total Urgent Emails:** {len(entries)}")

    if last_week_count > 0:
        diff = len(entries) - last_week_count
        if diff > 0:
            percent = (diff / last_week_count) * 100
            lines.append(f"- **This Week vs Last Week:** +{diff} (↑{percent:.1f}%)")
        elif diff < 0:
            percent = (abs(diff) / last_week_count) * 100
            lines.append(f"- **This Week vs Last Week:** {diff} (↓{percent:.1f}%)")
        else:
            lines.append("- **This Week vs Last Week:** No change")

    lines.append("")

    # Group by day
    by_day = {}
    for entry in entries:
        day = entry["timestamp"].strftime("%Y-%m-%d")
        day_name = entry["timestamp"].strftime("%A")
        if day not in by_day:
            by_day[day] = {"name": day_name, "entries": []}
        by_day[day]["entries"].append(entry)

    lines.append("## Daily Breakdown")
    lines.append("")

    for day in sorted(by_day.keys()):
        day_data = by_day[day]
        day_entries = day_data["entries"]
        day_name = day_data["name"]

        lines.append(f"### {day} {day_name} ({len(day_entries)} urgent)")
        lines.append("")

        for entry in day_entries:
            time_str = entry["timestamp"].strftime("%H:%M")
            lines.append(f"- **{time_str}** - {entry['reason']}")
            lines.append(f"  *{entry['snippet'][:100]}...*")
            lines.append("")

    # Top Urgent Reasons section
    if reason_stats:
        lines.append("## Top Urgent Reasons")
        for reason_type in sorted(
            reason_stats.keys(), key=lambda k: reason_stats[k], reverse=True
        ):
            count = reason_stats[reason_type]
            lines.append(f"- {reason_type}: {count}")
        lines.append("")

    return "\n".join(lines)


def _generate_action_items_with_llm(
    log_content: str, year: int, week: int, memory: Memory
) -> str:
    """Generate Action Items section using LLM analysis.

    Args:
        log_content: Content of urgent-log-recent for this week
        year: Year number
        week: Week number
        memory: Memory instance

    Returns:
        Markdown formatted Action Items section
    """
    # Filter log entries for this week
    week_entries = []
    for line in log_content.split("\n"):
        line = line.strip()
        if not line or "|" not in line:
            continue

        parts = line.split("|")
        if len(parts) < 3:
            continue

        try:
            entry_dt = datetime.fromisoformat(parts[0].strip())
            entry_year, entry_week, _ = entry_dt.isocalendar()
            if entry_year == year and entry_week == week:
                week_entries.append(line)
        except (ValueError, IndexError):
            continue

    if not week_entries:
        return "## Action Items\n\nNo urgent emails this week.\n"

    # Prepare LLM input
    llm_input = f"""Weekly urgent emails log (Week {week} of {year}):

{chr(10).join(week_entries)}

Based on these urgent emails, generate an actionable summary with:
1. How many emails still need reply
2. Key action items or follow-ups needed
3. Any patterns or recommendations

Keep it concise (3-5 bullet points)."""

    try:
        from connectonion.llm_do import llm_do

        action_items = llm_do(
            input=llm_input,
            system_prompt="You are a helpful email assistant. Analyze urgent email logs and suggest concrete action items in markdown bullet format.",
            model="co/gemini-2.5-flash",
        )

        return f"## Action Items\n\n{action_items}\n"
    except Exception as exc:
        _log(f"WARNING: Failed to generate action items with LLM: {exc}")
        return "## Action Items\n\n(LLM generation failed - check logs)\n"


def _generate_weekly_summary_with_actions(
    log_content: str, year: int, week: int, memory: Memory
) -> str:
    """Generate complete weekly summary including LLM-generated action items.

    This combines the base weekly summary with intelligent action items.
    """
    # Generate base summary
    base_summary = _generate_weekly_summary(log_content, year, week, memory)

    # Generate action items with LLM
    action_items = _generate_action_items_with_llm(log_content, year, week, memory)

    # Combine
    return base_summary + "\n" + action_items


# ============================================================================
# Main Logic
# ============================================================================


def main() -> int:
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Detect urgent emails and send notifications"
    )
    parser.add_argument(
        "--days-back",
        type=int,
        default=30,
        help="Check emails from last N days (default: 30)",
    )
    parser.add_argument(
        "--max-log-entries",
        type=int,
        default=100,
        help="Maximum entries to keep in urgent-log-recent (default: 100)",
    )
    parser.add_argument(
        "--generate-weekly",
        action="store_true",
        help="Generate weekly stats summary",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Detect urgency but don't send notifications",
    )

    args = parser.parse_args()

    _log("Starting urgent email detection...")

    # Initialize paths
    data_dir = PROJECT_ROOT / "data"
    data_dir.mkdir(parents=True, exist_ok=True)

    memory_file = data_dir / "memory.md"

    # Initialize tools
    memory = Memory(memory_file=str(memory_file))
    telegram = TelegramBotNotifier()

    # ========================================================================
    # Step 1: Read last check timestamp
    # ========================================================================
    _log("Reading last-check-timestamp from memory...")
    last_check_raw = memory.read_memory("last-check-timestamp")

    if "not found" in last_check_raw.lower():
        # First run - use days-back as fallback
        from datetime import timedelta

        last_check = datetime.now(timezone.utc) - timedelta(days=args.days_back)
        _log(f"First run - checking last {args.days_back} days")
    else:
        # Extract timestamp (format: "Memory: last-check-timestamp\n\n2026-03-24T...")
        lines = last_check_raw.split("\n")
        timestamp_line = None
        for line in lines:
            line = line.strip()
            if line and not line.startswith("Memory:"):
                timestamp_line = line
                break

        if timestamp_line:
            try:
                last_check = datetime.fromisoformat(timestamp_line)
                _log(f"Last check: {last_check.isoformat()}")
            except ValueError:
                _log(f"ERROR: Invalid timestamp format: {timestamp_line}")
                last_check = datetime.now(timezone.utc) - timedelta(days=args.days_back)
        else:
            last_check = datetime.now(timezone.utc) - timedelta(days=args.days_back)

    # ========================================================================
    # Step 2: Fetch new emails from Gmail API
    # ========================================================================
    _log(f"Fetching emails from Gmail API (after {last_check.isoformat()})...")
    new_emails = _fetch_emails_from_gmail(last_check, max_results=500)

    if not new_emails:
        _log("No new emails to process.")
        # Update timestamp and exit
        current_time = datetime.now(timezone.utc)
        memory.write_memory("last-check-timestamp", current_time.isoformat())
        return 0

    _log(f"Found {len(new_emails)} new emails")

    # Filter before LLM: self emails + automated/newsletter senders
    self_emails = _load_self_emails_from_env()
    if self_emails:
        _log(f"Loaded {len(self_emails)} self email identities from .env")
    else:
        _log("WARNING: No self email identity found in .env")

    filtered_emails, filter_stats = _filter_emails_for_urgency(new_emails, self_emails)
    _log(
        "Filtered candidates: "
        f"-{filter_stats['excluded_self']} self-sent, "
        f"-{filter_stats['excluded_automated']} automated/newsletter, "
        f"{len(filtered_emails)} remaining"
    )

    if not filtered_emails:
        _log(
            "No candidate emails remain after filtering. Updating timestamp and exiting."
        )
        current_time = datetime.now(timezone.utc)
        memory.write_memory("last-check-timestamp", current_time.isoformat())
        return 0

    # ========================================================================
    # Step 3: Load analysis rules from memory
    # ========================================================================
    _log("Loading analysis rules from memory...")

    sender_importance_raw = memory.read_memory("sender-importance")
    if "not found" in sender_importance_raw.lower():
        sender_importance = ""
    else:
        # Extract content after the header
        sender_importance = (
            sender_importance_raw.split("\n\n", 1)[1]
            if "\n\n" in sender_importance_raw
            else sender_importance_raw
        )

    user_overrides_raw = memory.read_memory("user-urgency-overrides")
    if "not found" in user_overrides_raw.lower():
        user_overrides = ""
    else:
        user_overrides = (
            user_overrides_raw.split("\n\n", 1)[1]
            if "\n\n" in user_overrides_raw
            else user_overrides_raw
        )

    rules = {
        "sender_importance": sender_importance,
        "user_overrides": user_overrides,
    }

    # ========================================================================
    # Step 4: Batch LLM urgency detection
    # ========================================================================
    _log("Running batch LLM urgency detection...")

    llm_input = _format_emails_for_llm(filtered_emails, rules)
    prompt_path = PROJECT_ROOT / "prompts" / "detect_urgent.md"

    try:
        result = llm_do(
            input=llm_input,
            output=UrgentEmailBatch,
            system_prompt=str(prompt_path),
            model="co/gemini-2.5-flash",
        )
    except Exception as exc:
        _log(f"ERROR: LLM detection failed: {exc}")
        return 1

    _log(f"LLM detected {len(result.results)} email results")

    # ========================================================================
    # Step 5: Filter urgent emails and check for duplicates
    # ========================================================================
    urgent_items = [item for item in result.results if item.is_urgent]
    _log(f"Found {len(urgent_items)} urgent emails")

    if urgent_items:
        # Read already-notified keys (format: id|date)
        notified_raw = memory.read_memory("notified-urgent-ids")
        if "not found" in notified_raw.lower():
            notified_keys = set()
        else:
            # Extract keys from memory content
            lines = notified_raw.split("\n")
            notified_keys = set()
            for line in lines:
                line = line.strip()
                if line and not line.startswith("Memory:"):
                    notified_keys.add(line)

        _log(f"Already notified: {len(notified_keys)} unique id|date combinations")

        # Filter out already-notified (using id|date composite key)
        new_urgent_items = []
        for item in urgent_items:
            email = next((e for e in filtered_emails if e["id"] == item.email_id), None)
            if not email:
                continue

            # Create composite key: id|date
            notified_key = f"{item.email_id}|{email['date']}"
            if notified_key not in notified_keys:
                new_urgent_items.append(item)

        _log(f"New urgent emails to notify: {len(new_urgent_items)}")

        # ====================================================================
        # Step 6: Send Telegram notifications
        # ====================================================================
        if new_urgent_items and not args.dry_run:
            _log("Sending Telegram notifications...")
            for item in new_urgent_items:
                # Find corresponding email
                email = next(
                    (e for e in filtered_emails if e["id"] == item.email_id), None
                )
                if not email:
                    continue

                message = _format_telegram_alert(email, item)
                result_msg = telegram.telegram_send_text_message(
                    message, parse_mode="HTML"
                )

                if "successfully" in result_msg.lower():
                    _log(f"✓ Notified: {item.email_id}")
                    notified_keys.add(f"{item.email_id}|{email['date']}")
                else:
                    _log(f"✗ Notification failed for {item.email_id}: {result_msg}")

        elif args.dry_run:
            _log("DRY RUN - skipping notifications")
            for item in new_urgent_items:
                _log(f"  Would notify: {item.email_id} (score: {item.urgency_score})")

        # ====================================================================
        # Step 7: Update memory keys
        # ====================================================================
        _log("Updating memory keys...")

        # 7.1: Update notified-urgent-ids (composite key: id|date)
        memory.write_memory("notified-urgent-ids", "\n".join(sorted(notified_keys)))

        # 7.2: Update urgent-log-recent
        urgent_log_raw = memory.read_memory("urgent-log-recent")
        if "not found" in urgent_log_raw.lower():
            log_lines = []
        else:
            # Extract existing log lines
            content = (
                urgent_log_raw.split("\n\n", 1)[1] if "\n\n" in urgent_log_raw else ""
            )
            log_lines = [line for line in content.split("\n") if line.strip()]

        # Append new urgent entries
        for item in urgent_items:
            email = next((e for e in filtered_emails if e["id"] == item.email_id), None)
            if not email:
                continue

            timestamp = email["parsed_date"].isoformat()
            reason = "; ".join(item.reasons[:2])  # First 2 reasons
            snippet = email["snippet"][:100]

            log_entry = f"{timestamp} | {reason} | {snippet}"
            log_lines.append(log_entry)

        # Keep only max_log_entries most recent
        log_lines = log_lines[-args.max_log_entries :]
        memory.write_memory("urgent-log-recent", "\n".join(log_lines))

    # ========================================================================
    # Step 8: Update last-check-timestamp
    # ========================================================================
    current_time = datetime.now(timezone.utc)
    memory.write_memory("last-check-timestamp", current_time.isoformat())
    _log(f"Updated last-check-timestamp: {current_time.isoformat()}")

    # ========================================================================
    # Step 9: Generate weekly stats (if requested)
    # ========================================================================
    if args.generate_weekly:
        _log("Generating weekly summary...")
        now = datetime.now()
        year, week, _ = now.isocalendar()
        key = f"weekly-stats-{year}-w{week:02d}"

        log_raw = memory.read_memory("urgent-log-recent")
        log_content = log_raw.split("\n\n", 1)[1] if "\n\n" in log_raw else ""

        summary = _generate_weekly_summary_with_actions(log_content, year, week, memory)
        memory.write_memory(key, summary)
        _log(f"Weekly summary saved to memory key: {key}")
        if args.dry_run:
            _log("DRY RUN - skipping weekly summary Telegram push")
        else:
            weekly_message = _format_weekly_summary_telegram(key, summary)
            push_result = telegram.telegram_send_text_message(
                weekly_message, parse_mode="HTML"
            )
            if "successfully" in push_result.lower():
                _log("Weekly summary pushed to Telegram")
            else:
                _log(f"WARNING: Weekly summary Telegram push failed: {push_result}")

    _log("Detection complete.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
