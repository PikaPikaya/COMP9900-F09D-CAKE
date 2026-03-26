"""sync_inbox tool for email-agent.

Runs `cron/sync_gmail_inbox.py` and returns a concise report for the frontend.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path
from typing import Optional


def _project_root() -> Path:
    # email-agent1/tools/* -> email-agent1/
    return Path(__file__).resolve().parent.parent


def _extract(pattern: str, text: str) -> Optional[str]:
    m = re.search(pattern, text, flags=re.IGNORECASE)
    return m.group(1).strip() if m else None


def sync_inbox(days_back: int = 5, timeout_seconds: int = 300) -> str:
    """Sync Gmail inbox metadata (and contacts basic fields) into local cache.

    Args:
        days_back: Forward to `--days-back` (default 5).
        timeout_seconds: Max execution time for the sync script.

    Returns:
        A short human-readable report string.
    """
    root = _project_root()
    script_path = root / "cron" / "sync_gmail_inbox.py"
    if not script_path.exists():
        return "Sync failed: missing script `cron/sync_gmail_inbox.py`."

    cmd = [
        sys.executable,
        str(script_path),
        f"--days-back={int(days_back)}",
    ]

    try:
        proc = subprocess.run(
            cmd,
            cwd=str(root),
            capture_output=True,
            text=True,
            timeout=int(timeout_seconds),
            shell=False,
        )
    except subprocess.TimeoutExpired:
        return f"Sync failed: sync_gmail_inbox.py timed out after {timeout_seconds}s."
    except Exception as exc:
        return f"Sync failed: {exc}"

    stdout = (proc.stdout or "").strip()
    stderr = (proc.stderr or "").strip()
    full_text = "\n".join([t for t in [stdout, stderr] if t])

    if proc.returncode != 0:
        # Show the most useful part of the error log.
        err_line = _extract(r"ERROR:\s*(.+)", full_text) or (stderr.splitlines()[-1] if stderr else "")
        return f"Sync script exited with code {proc.returncode}. Error: {err_line}"

    # Expected lines:
    # [run #1] Synced: X new, Y updated. Total emails in cache: Z
    # [run #1] Contacts: A new, B updated. Total contacts in cache: C
    emails_new = _extract(r"Synced:\s*(\d+)\s+new,\s*(\d+)\s+updated\.\s+Total emails in cache:\s*(\d+)", full_text)
    # Above returns only first group; extract all with separate regex:
    m_emails = re.search(
        r"Synced:\s*(\d+)\s+new,\s*(\d+)\s+updated\.\s*Total emails in cache:\s*(\d+)",
        full_text,
        flags=re.IGNORECASE,
    )
    if m_emails:
        emails_new_count = m_emails.group(1)
        emails_updated_count = m_emails.group(2)
        emails_total_count = m_emails.group(3)
    else:
        emails_new_count = None
        emails_updated_count = None
        emails_total_count = None

    m_contacts = re.search(
        r"Contacts:\s*(\d+)\s+new,\s*(\d+)\s+updated\.\s*Total contacts in cache:\s*(\d+)",
        full_text,
        flags=re.IGNORECASE,
    )
    if m_contacts:
        contacts_new_count = m_contacts.group(1)
        contacts_updated_count = m_contacts.group(2)
        contacts_total_count = m_contacts.group(3)
    else:
        contacts_new_count = None
        contacts_updated_count = None
        contacts_total_count = None

    mode_new = _extract(r"mode=once.*days_back=([0-9]+)", full_text) or _extract(r"mode=interval.*days_back=([0-9]+)", full_text)

    lines = ["Sync completed."]
    if mode_new:
        lines.append(f"Days back: {mode_new}")

    if emails_new_count is not None:
        lines.append(
            f"Emails synced: {emails_new_count} new, {emails_updated_count} updated. Total in cache: {emails_total_count}."
        )
    else:
        lines.append("Emails synced: (metrics not found in script output).")

    if contacts_new_count is not None:
        lines.append(
            f"Contacts updated: {contacts_new_count} new, {contacts_updated_count} updated. Total in cache: {contacts_total_count}."
        )
    else:
        lines.append("Contacts updated: (metrics not found in script output).")

    return "\n".join(lines)

