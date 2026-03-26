"""
Gmail inbox sync to local data/emails.csv.

Purpose:
- Keep local cache in sync with Gmail inbox (metadata + snippet only).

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
import time
from datetime import datetime, timedelta
from pathlib import Path

from connectonion import Gmail


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _log(message: str) -> None:
    print(f"[{_now()}] {message}", flush=True)


def _extract_email_address(raw: str) -> str:
    """Extract email address from 'Name <email@domain.com>' format.
    
    Args:
        raw: Raw email string (e.g., "John Doe <john@example.com>")
    
    Returns:
        Email address in lowercase (e.g., "john@example.com")
    """
    import re
    matches = re.findall(r'[\w.+-]+@[\w.-]+\.\w+', raw)
    return matches[0].lower() if matches else raw.lower()


def _extract_display_name(raw: str) -> str:
    """Extract display name from 'Name <email>' format.
    
    Args:
        raw: Raw email string
    
    Returns:
        Display name or empty string
    """
    if "<" in raw and ">" in raw:
        name = raw[:raw.index("<")].strip()
        return name.strip('"').strip("'").strip()
    return ""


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
    if args.interval_seconds is None:
        _log(f"mode=once, days_back={args.days_back}")
    else:
        _log(f"mode=interval every {args.interval_seconds}s, days_back={args.days_back}")

    run_count = 0
    while not stop["requested"]:
        run_count += 1
        try:
            _log(f"[run #{run_count}] syncing...")

            # Sync emails manually to control CSV format (UPSERT mode)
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
                
                # Track contacts for incremental update
                contact_activity = {}  # email -> {"name": str, "last_contact": str, "count": int}
                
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
                    
                    # Extract contacts from From and To fields
                    from_raw = headers.get("From", "")
                    to_raw = headers.get("To", "")
                    date_str = headers.get("Date", "")
                    
                    for raw_field in [from_raw, to_raw]:
                        if not raw_field:
                            continue
                        
                        # Handle multiple recipients in To field
                        for part in raw_field.split(","):
                            email_addr = _extract_email_address(part.strip())
                            if not email_addr or "@" not in email_addr:
                                continue
                            
                            display_name = _extract_display_name(part.strip())
                            
                            if email_addr not in contact_activity:
                                contact_activity[email_addr] = {
                                    "name": display_name,
                                    "last_contact": date_str,
                                    "count": 0,
                                }
                            
                            # Update to latest date and increment count
                            contact_activity[email_addr]["count"] += 1
                            if date_str:
                                # Keep most recent date
                                contact_activity[email_addr]["last_contact"] = date_str
                    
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
                
                # ============================================================
                # Update contacts.csv with incremental contact activity
                # ============================================================
                if contact_activity:
                    _log(f"Updating contacts.csv with {len(contact_activity)} contacts...")
                    
                    # Read existing contacts
                    existing_contacts = {}
                    if contacts_csv.exists():
                        with open(contacts_csv, "r", encoding="utf-8") as f:
                            reader = csv.DictReader(f)
                            for row in reader:
                                email_key = row.get("email", "").strip().lower()
                                if email_key:
                                    existing_contacts[email_key] = row
                    
                    # Update with new activity
                    contacts_updated = 0
                    contacts_added = 0
                    
                    for email_addr, activity in contact_activity.items():
                        if email_addr in existing_contacts:
                            # Update existing: increment frequency, update last_contact
                            contact = existing_contacts[email_addr]
                            old_freq = int(contact.get("frequency", 0) or 0)
                            contact["frequency"] = str(old_freq + activity["count"])
                            contact["last_contact"] = activity["last_contact"]
                            # Update name only if it was empty
                            if not contact.get("name") and activity["name"]:
                                contact["name"] = activity["name"]
                            contacts_updated += 1
                        else:
                            # Add new contact with basic fields
                            existing_contacts[email_addr] = {
                                "email": email_addr,
                                "name": activity["name"],
                                "frequency": str(activity["count"]),
                                "last_contact": activity["last_contact"],
                                "type": "",
                                "company": "",
                                "relationship": "",
                                "priority": "",
                                "deal": "",
                                "next_contact_date": "",
                                "tags": "",
                                "notes": "",
                            }
                            contacts_added += 1
                    
                    # Write back to contacts.csv
                    fieldnames = [
                        "email", "name", "frequency", "last_contact",
                        "type", "company", "relationship", "priority",
                        "deal", "next_contact_date", "tags", "notes"
                    ]
                    
                    clean_contacts = []
                    for contact_dict in existing_contacts.values():
                        clean_row = {field: contact_dict.get(field, "") for field in fieldnames}
                        clean_contacts.append(clean_row)
                    
                    with open(contacts_csv, "w", newline="", encoding="utf-8") as f:
                        writer = csv.DictWriter(f, fieldnames=fieldnames)
                        writer.writeheader()
                        writer.writerows(clean_contacts)
                    
                    _log(
                        f"[run #{run_count}] Contacts: {contacts_added} new, {contacts_updated} updated. "
                        f"Total contacts in cache: {len(existing_contacts)}"
                    )
                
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
