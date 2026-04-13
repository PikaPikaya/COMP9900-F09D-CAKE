"""Weekly summary helper tool for email-agent."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path


def _extract_key_block(memory_text: str, key: str) -> str:
    """Extract markdown block under `## key` until next heading."""
    lines = memory_text.splitlines()
    header = f"## {key}"
    start_idx = -1
    for i, line in enumerate(lines):
        if line.strip() == header:
            start_idx = i + 1
            break
    if start_idx == -1:
        return ""

    block = []
    for i in range(start_idx, len(lines)):
        line = lines[i]
        if i > start_idx and line.startswith("## "):
            break
        block.append(line)
    return "\n".join(block).strip()


def show_weekly_summary() -> str:
    """Return current week's summary from memory key `weekly-stats-YYYY-wWW`.

    Returns:
        Weekly report markdown, or a friendly message when missing.
    """
    now = datetime.now()
    year, week, _ = now.isocalendar()
    key = f"weekly-stats-{year}-w{week:02d}"

    memory_file = Path("data/memory.md")
    if not memory_file.exists():
        return (
            f"Weekly summary not found yet for `{key}`.\n"
            "Reason: `data/memory.md` does not exist.\n"
            "Please generate it first with: `python cron/detect_urgent_emails.py --generate-weekly`."
        )

    memory_text = memory_file.read_text(encoding="utf-8")
    block = _extract_key_block(memory_text, key)
    if not block:
        return (
            f"Weekly summary report has not been generated yet for `{key}`.\n"
            "Please run: `python cron/detect_urgent_emails.py --generate-weekly`."
        )

    return f"## {key}\n\n{block}"

