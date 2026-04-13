"""
Gmail inbox sync to local data/emails.csv and data/contacts.csv.

Purpose:
- Keep local cache in sync with Gmail inbox (metadata + body).
- Sync contacts with CRM data preservation.
- Analyze new contacts and update memory.

Default: run one sync and exit.
Optional: pass --interval-seconds N to repeat every N seconds until stopped (SIGINT/SIGTERM).

Usage:
    python cron/sync_gmail_inbox.py
    python cron/sync_gmail_inbox.py --days-back 30
    python cron/sync_gmail_inbox.py --interval-seconds 180 --days-back 30
"""

from __future__ import annotations

import argparse
import csv
import os
import signal
import sys
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import List

from connectonion import Gmail


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _log(message: str) -> None:
    print(f"[{_now()}] {message}", flush=True)


def _get_existing_emails(contacts_csv: Path) -> set:
    """Read existing email addresses from contacts.csv."""
    existing = set()
    if contacts_csv.exists() and contacts_csv.stat().st_size > 0:
        with open(contacts_csv, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                email = row.get("email", "").strip().lower()
                if email:
                    existing.add(email)
    return existing


def _get_new_contacts(contacts_csv: Path, existing_emails: set) -> List[str]:
    """Compare contacts.csv with existing emails to find new contacts."""
    new_contacts = []
    if contacts_csv.exists() and contacts_csv.stat().st_size > 0:
        with open(contacts_csv, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                email = row.get("email", "").strip().lower()
                if email and email not in existing_emails:
                    new_contacts.append(email)
    return new_contacts


def _run_crm_analysis(new_contacts: List[str]) -> None:
    """Analyze new contacts and update memory.

    Args:
        new_contacts: List of new contact email addresses.
    """
    try:
        from connectonion import Agent, Memory, WebFetch

        if not new_contacts:
            _log("[CRM] No new contacts to analyze")
            return

        _log(f"[CRM] Starting analysis for {len(new_contacts)} new contacts...")

        # Create tool instances
        project_root = Path(__file__).resolve().parent.parent
        memory = Memory(memory_file=str(project_root / "data" / "memory.md"))
        web = WebFetch()
        gmail = Gmail()

        # Create CRM sync agent
        crm_sync = Agent(
            name="crm-sync",
            system_prompt=str(project_root / "prompts" / "crm_sync.md"),
            tools=[gmail, memory, web],
            max_iterations=20,
            model="co/gemini-3-flash-preview",
            log=False,
        )

        # Run analysis with specific new contacts
        contacts_str = ", ".join(new_contacts)
        result = crm_sync.input(
            f"Analyze these new contacts and update memory: {contacts_str}\n"
            "1. Read existing memory first\n"
            "2. Analyze each new contact (domain, categorize)\n"
            "3. Update contacts.csv with type, priority, notes, tags\n"
            "4. Merge new contacts into memory"
        )

        _log(f"[CRM] Analysis completed: {result[:150]}...")

    except Exception as exc:
        _log(f"[CRM] Analysis failed: {exc}")


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Sync Gmail inbox to data/emails.csv (default: one run; use --interval-seconds to loop)"
    )
    parser.add_argument(
        "--interval-seconds",
        type=int,
        default=None,
        metavar="N",
        help="If set, repeat sync every N seconds until stopped; omit for a single sync and exit",
    )
    parser.add_argument(
        "--days-back",
        type=int,
        default=5,
        help="How many days of emails to include when syncing (default: 5)",
    )
    parser.add_argument(
        "--exclude-domains",
        type=str,
        default="",
        help="Comma-separated domains to exclude from contacts (e.g., 'mycompany.com,myorg.ai')",
    )
    return parser.parse_args()


def main() -> int:
    args = _parse_args()

    if args.interval_seconds is not None and args.interval_seconds <= 0:
        _log("ERROR: --interval-seconds must be > 0 when provided")
        return 1
    if args.days_back <= 0:
        _log("ERROR: --days-back must be > 0")
        return 1

    project_root = Path(__file__).resolve().parent.parent
    data_dir = project_root / "data"
    data_dir.mkdir(parents=True, exist_ok=True)

    emails_csv = data_dir / "emails.csv"
    contacts_csv = data_dir / "contacts.csv"

    # Optional environment hint; authentication still relies on co auth/google tokens.
    linked_gmail = os.getenv("LINKED_GMAIL", "").lower()
    if linked_gmail and linked_gmail != "true":
        _log("WARNING: LINKED_GMAIL is not true, sync may fail without Gmail auth.")

    # Initialize Gmail with CSV paths
    gmail = Gmail(emails_csv=str(emails_csv), contacts_csv=str(contacts_csv))

    stop = {"requested": False}

    def _handle_stop(signum, _frame):
        stop["requested"] = True
        _log(f"Received signal {signum}, stopping gracefully...")

    signal.signal(signal.SIGINT, _handle_stop)
    signal.signal(signal.SIGTERM, _handle_stop)

    _log("Starting Gmail inbox sync job")
    _log(f"emails_csv={emails_csv}")
    _log(f"contacts_csv={contacts_csv}")
    if args.interval_seconds is None:
        _log(f"mode=once, days_back={args.days_back}")
    else:
        _log(
            f"mode=interval every {args.interval_seconds}s, days_back={args.days_back}"
        )

    run_count = 0
    while not stop["requested"]:
        run_count += 1
        try:
            _log(f"[run #{run_count}] syncing...")

            # Read existing contacts BEFORE sync to identify new ones later
            existing_emails_before = _get_existing_emails(contacts_csv)

            # Sync emails using official method (includes body)
            email_result = gmail.sync_emails(days_back=args.days_back)
            _log(f"[run #{run_count}] {email_result}")

            # Sync contacts using official method (preserves CRM data)
            contact_result = gmail.sync_contacts(exclude_domains=args.exclude_domains)
            _log(f"[run #{run_count}] {contact_result}")

            # Identify new contacts by comparing before and after
            new_contacts = _get_new_contacts(contacts_csv, existing_emails_before)
            if new_contacts:
                _log(f"[run #{run_count}] New contacts: {', '.join(new_contacts)}")
            else:
                _log(f"[run #{run_count}] No new contacts found")

            # Start CRM analysis and wait for completion (with timeout)
            if new_contacts:
                _log(f"[run #{run_count}] Starting CRM analysis...")
                crm_thread = threading.Thread(
                    target=_run_crm_analysis,
                    args=(new_contacts,),
                    daemon=True,
                )
                crm_thread.start()

                # Wait for CRM analysis to complete (max 120 seconds)
                crm_thread.join(timeout=120)

                if crm_thread.is_alive():
                    _log(
                        f"[run #{run_count}] CRM analysis still running (timeout reached)"
                    )
                else:
                    _log(f"[run #{run_count}] CRM analysis completed")

        except Exception as exc:
            _log(f"[run #{run_count}] ERROR: {exc}")

        if args.interval_seconds is None:
            break

        for _ in range(args.interval_seconds):
            if stop["requested"]:
                break
            time.sleep(1)

    _log("Sync job stopped.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
