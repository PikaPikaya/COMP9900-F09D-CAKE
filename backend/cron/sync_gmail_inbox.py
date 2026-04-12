"""
Periodic Gmail inbox sync job.

Purpose:
- Keep local cache file data/emails.csv in sync with Gmail inbox.
- Run continuously with a configurable interval (default: every 3 minutes).

Usage:
    python cron/sync_gmail_inbox.py
    python cron/sync_gmail_inbox.py --interval-seconds 180 --days-back 30
"""

from __future__ import annotations

import argparse
import os
import signal
import sys
import time
from datetime import datetime
from pathlib import Path

from connectonion import Gmail


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _log(message: str) -> None:
    print(f"[{_now()}] {message}", flush=True)


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Periodically sync Gmail inbox to data/emails.csv"
    )
    parser.add_argument(
        "--interval-seconds",
        type=int,
        default=60,
        help="Sync interval in seconds (default: 180, i.e., 3 minutes)",
    )
    parser.add_argument(
        "--days-back",
        type=int,
        default=5,
        help="How many days of emails to include when syncing (default: 30)",
    )
    parser.add_argument(
        "--run-once",
        action="store_true",
        help="Run one sync and exit (useful for testing)",
    )
    return parser.parse_args()


def main() -> int:
    args = _parse_args()

    if args.interval_seconds <= 0:
        _log("ERROR: --interval-seconds must be > 0")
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

    # Use custom emails_csv path to avoid 'body' field that breaks CSV format
    # We'll manually write with snippet only (matching get_all_contacts format)
    gmail = Gmail(emails_csv=None, contacts_csv=str(contacts_csv))

    stop = {"requested": False}

    def _handle_stop(signum, _frame):
        stop["requested"] = True
        _log(f"Received signal {signum}, stopping gracefully...")

    signal.signal(signal.SIGINT, _handle_stop)
    signal.signal(signal.SIGTERM, _handle_stop)

    _log("Starting Gmail inbox sync job")
    _log(f"emails_csv={emails_csv}")
    _log(f"interval_seconds={args.interval_seconds}, days_back={args.days_back}")

    run_count = 0
    while not stop["requested"]:
        run_count += 1
        try:
            _log(f"[run #{run_count}] syncing...")
            
            # Sync emails manually to control CSV format (UPSERT mode)
            import csv
            from datetime import datetime, timedelta
            
            # Get Gmail service
            service = gmail._get_service()
            
            # Read existing emails into dict (id -> row)
            existing_emails = {}
            if emails_csv.exists():
                with open(emails_csv, "r", encoding="utf-8") as f:
                    reader = csv.DictReader(f)
                    for row in reader:
                        # Only keep rows with valid id
                        if row.get("id"):
                            existing_emails[row["id"]] = row
            
            # Build query for date range
            after_date = (datetime.now() - timedelta(days=args.days_back)).strftime("%Y/%m/%d")
            query = f"after:{after_date}"
            
            # Fetch email IDs
            messages = []
            page_token = None
            while True:
                results = service.users().messages().list(
                    userId="me",
                    q=query,
                    maxResults=100,
                    pageToken=page_token
                ).execute()
                messages.extend(results.get("messages", []))
                page_token = results.get("nextPageToken")
                if not page_token:
                    break
            
            if not messages:
                _log(f"[run #{run_count}] No emails in date range")
            else:
                # Fetch details for all messages (upsert mode)
                updated_count = 0
                new_count = 0
                
                for msg in messages:
                    message = service.users().messages().get(
                        userId="me",
                        id=msg["id"],
                        format="metadata",
                        metadataHeaders=["From", "To", "Subject", "Date"]
                    ).execute()
                    
                    headers = {h["name"]: h["value"] for h in message.get("payload", {}).get("headers", [])}
                    
                    email_data = {
                        "id": msg["id"],
                        "thread_id": message.get("threadId", ""),
                        "from_email": headers.get("From", ""),
                        "to_email": headers.get("To", ""),
                        "subject": headers.get("Subject", ""),
                        "date": headers.get("Date", ""),
                        "snippet": message.get("snippet", ""),
                    }
                    
                    # Upsert: update if exists, add if new
                    if msg["id"] in existing_emails:
                        existing_emails[msg["id"]] = email_data
                        updated_count += 1
                    else:
                        existing_emails[msg["id"]] = email_data
                        new_count += 1
                
                # Write all emails back to CSV (complete rewrite)
                fieldnames = ["id", "thread_id", "from_email", "to_email", "subject", "date", "snippet"]
                
                # Ensure all rows have exactly these fields
                clean_rows = []
                for email_dict in existing_emails.values():
                    clean_row = {field: email_dict.get(field, "") for field in fieldnames}
                    clean_rows.append(clean_row)
                
                with open(emails_csv, "w", newline="", encoding="utf-8") as f:
                    writer = csv.DictWriter(f, fieldnames=fieldnames)
                    writer.writeheader()
                    writer.writerows(clean_rows)
                
                _log(
                    f"[run #{run_count}] Synced: {new_count} new, {updated_count} updated. "
                    f"Total emails in cache: {len(existing_emails)}"
                )
                
        except Exception as exc:
            _log(f"[run #{run_count}] ERROR: {exc}")

        if args.run_once:
            break

        for _ in range(args.interval_seconds):
            if stop["requested"]:
                break
            time.sleep(1)

    _log("Sync job stopped.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
