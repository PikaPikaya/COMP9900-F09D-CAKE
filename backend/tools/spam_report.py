"""Spam and newsletter report tool for email-agent.

Reads data/spam_newsletters.md (written by cron/sync_gmail_inbox.py) and
returns a formatted report of detected spam and unwanted newsletters.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _extract_key_block(memory_text: str, key: str) -> str:
    """Extract markdown block under `## key` until the next `##` heading."""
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
        if i > start_idx and lines[i].startswith("## "):
            break
        block.append(lines[i])
    return "\n".join(block).strip()


def _fmt_timestamp(ts: str) -> str:
    """Convert ISO 8601 string to 'YYYY-MM-DD HH:MM UTC'."""
    try:
        dt = datetime.fromisoformat(ts.strip().replace("Z", "+00:00"))
        return dt.strftime("%Y-%m-%d %H:%M UTC")
    except (ValueError, AttributeError):
        return ts or "unknown"


def _parse_spam_records(block: str) -> list[dict]:
    """Parse spam-list block.

    Record format (pipe-delimited):
        email_id | from_email | subject | detected_at | confidence | reasons
    """
    items: list[dict] = []
    for line in block.splitlines():
        line = line.strip()
        if not line or line.startswith("Memory:"):
            continue
        parts = [p.strip() for p in line.split("|")]
        if len(parts) >= 6:
            items.append(
                {
                    "email_id": parts[0],
                    "from": parts[1],
                    "subject": parts[2],
                    "detected_at": parts[3],
                    "confidence": parts[4],
                    "reasons": parts[5],
                }
            )
    return items


def _parse_newsletter_records(block: str) -> list[dict]:
    """Parse newsletter-list block.

    Record format (pipe-delimited):
        TYPE | email_id | from_email | subject | detected_at | confidence | reasons
    """
    items: list[dict] = []
    for line in block.splitlines():
        line = line.strip()
        if not line or line.startswith("Memory:"):
            continue
        parts = [p.strip() for p in line.split("|")]
        if len(parts) >= 7:
            items.append(
                {
                    "type": parts[0],  # PROMO | REGULAR
                    "email_id": parts[1],
                    "from": parts[2],
                    "subject": parts[3],
                    "detected_at": parts[4],
                    "confidence": parts[5],
                    "reasons": parts[6],
                }
            )
    return items


# ---------------------------------------------------------------------------
# Public tool
# ---------------------------------------------------------------------------


def show_spam_newsletters(limit: int = 10) -> str:
    """Show a report of spam and unwanted newsletters detected during email sync.

    Reads from data/spam_newsletters.md (written automatically by
    cron/sync_gmail_inbox.py). Output lists recent spam and newsletters
    grouped by type, newest-first.

    Args:
        limit: Max number of recent items to show per category (default 10, max 50).

    Returns:
        Formatted markdown report string.
    """
    limit = max(1, min(limit, 50))

    memory_file = Path("data/spam_newsletters.md")
    if not memory_file.exists():
        return (
            "No spam/newsletter data found yet.\n"
            "Detection runs automatically during email sync.\n"
            "Start it with: `python cron/sync_gmail_inbox.py`"
        )

    try:
        memory_text = memory_file.read_text(encoding="utf-8")
    except OSError as exc:
        return f"Error reading spam_newsletters.md: {exc}"

    # --- timestamps ---
    ts_block = _extract_key_block(memory_text, "last-scan-timestamp")
    last_scan = _fmt_timestamp(ts_block.strip())

    # --- spam ---
    spam_block = _extract_key_block(memory_text, "spam-list")
    spam_items = _parse_spam_records(spam_block)

    # --- newsletters ---
    nl_block = _extract_key_block(memory_text, "newsletter-list")
    nl_items = _parse_newsletter_records(nl_block)
    promo_count = sum(1 for x in nl_items if x["type"] == "PROMO")
    regular_count = sum(1 for x in nl_items if x["type"] == "REGULAR")

    # ---------------------------------------------------------------
    # Header
    # ---------------------------------------------------------------
    lines: list[str] = [
        f"# Spam & Newsletter Report  (Last scan: {last_scan})",
        "",
        f"🚫  Spam detected:        **{len(spam_items)}**",
        f"📧  Newsletters detected: **{len(nl_items)}**",
    ]
    if nl_items:
        lines.append(f"     • Promotional: {promo_count}")
        lines.append(f"     • Regular subscriptions: {regular_count}")
    lines.append("")

    # ---------------------------------------------------------------
    # Empty state
    # ---------------------------------------------------------------
    if not spam_items and not nl_items:
        lines.append("✅  No spam or unwanted newsletters detected yet.")
        lines.append("\nAll emails processed so far appear to be legitimate.")
        return "\n".join(lines)

    # ---------------------------------------------------------------
    # Spam section (newest-first, capped at limit)
    # ---------------------------------------------------------------
    if spam_items:
        shown = spam_items[-limit:][::-1]  # last N, reversed → newest first
        lines.append(f"## 🚫 Spam  (recent {len(shown)} of {len(spam_items)})")
        lines.append("")
        for idx, item in enumerate(shown, 1):
            lines.append(f"{idx}. **[{item['detected_at']}]**  `{item['from']}`")
            lines.append(f"   Subject: {item['subject']}")
            lines.append(f"   Confidence: {item['confidence']}  •  {item['reasons']}")
            lines.append("")

    # ---------------------------------------------------------------
    # Newsletter section (newest-first, capped at limit)
    # ---------------------------------------------------------------
    if nl_items:
        shown_nl = nl_items[-limit:][::-1]
        lines.append(f"## 📧 Newsletters  (recent {len(shown_nl)} of {len(nl_items)})")
        lines.append("")
        for idx, item in enumerate(shown_nl, 1):
            emoji = "🛍️" if item["type"] == "PROMO" else "📰"
            type_label = "Promotional" if item["type"] == "PROMO" else "Regular"
            lines.append(
                f"{idx}. {emoji} **[{item['detected_at']}]**  `{item['from']}`"
            )
            lines.append(f"   Subject: {item['subject']}")
            lines.append(f"   Type: {type_label}  •  Confidence: {item['confidence']}")
            lines.append(f"   Reasons: {item['reasons']}")
            lines.append("")

    return "\n".join(lines).rstrip()
