"""
Writing Style Extraction Script

Purpose:
- Fetch sent emails from Gmail API
- Group by recipient
- Analyze writing style using LLM
- Store style profiles in data/writing_style.md

Usage:
    python cron/extract_writing_style.py
    python cron/extract_writing_style.py --days-back 30 --max-emails-per-recipient 10
    python cron/extract_writing_style.py --dry-run
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from pydantic import BaseModel

# Add project root to path for imports
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from connectonion import Memory  # noqa: E402
from connectonion.llm_do import llm_do  # noqa: E402


# ============================================================================
# Pydantic Models for LLM Structured Output
# ============================================================================


class ToneAnalysis(BaseModel):
    """Tone analysis result."""

    formality: str  # formal / semi-formal / casual
    warmth: str  # warm / neutral / reserved
    humor: str  # none / subtle / moderate
    seriousness: str  # serious / balanced / relaxed


class StructureAnalysis(BaseModel):
    """Structure analysis result."""

    avg_length: str  # short / medium / long
    avg_word_count: int
    typical_greeting: str
    typical_closing: str
    signature: str


class LanguageAnalysis(BaseModel):
    """Language patterns analysis result."""

    high_frequency_phrases: list[str]
    sentence_patterns: list[str]
    vocabulary_level: str  # simple / moderate / sophisticated
    unique_expressions: list[str]


class WritingStyleProfile(BaseModel):
    """Complete writing style profile."""

    tone: ToneAnalysis
    structure: StructureAnalysis
    language: LanguageAnalysis
    example_snippets: list[str]
    confidence: str  # high / medium / low


# ============================================================================
# Helper Functions
# ============================================================================


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _log(message: str) -> None:
    print(f"[{_now()}] {message}", flush=True)


def _extract_email_address(raw: str) -> str:
    """Extract email address from 'Name <email@domain.com>' format."""
    if not raw:
        return ""
    matches = re.findall(r"[\w.+-]+@[\w.-]+\.\w+", raw)
    return matches[0].lower() if matches else raw.lower()


def _extract_self_emails() -> set[str]:
    """Load self email identities from environment variables."""
    candidates: set[str] = set()
    for key in ("GMAIL_ADDRESS", "GOOGLE_EMAIL"):
        raw = os.getenv(key, "")
        if raw:
            for part in re.split(r"[,\s;]+", raw.strip()):
                if "@" in part:
                    email = _extract_email_address(part)
                    if email:
                        candidates.add(email)
    return candidates


def _fetch_sent_emails(after_timestamp: datetime, max_results: int = 500) -> list[dict]:
    """Fetch sent emails from Gmail API after given timestamp.

    Args:
        after_timestamp: Only fetch emails after this time
        max_results: Maximum number of emails to fetch

    Returns:
        List of email dicts with keys: id, to_email, subject, date, body, parsed_date
    """
    from connectonion import Gmail

    gmail = Gmail()
    service = gmail._get_service()

    # Build query for sent emails
    after_date = after_timestamp.strftime("%Y/%m/%d")
    query = f"in:sent after:{after_date}"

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
                    metadataHeaders=["To", "Subject", "Date"],
                )
                .execute()
            )

            headers = {
                h["name"]: h["value"]
                for h in message.get("payload", {}).get("headers", [])
            }

            # Parse date
            date_str = headers.get("Date", "")
            parsed_date = None
            if date_str:
                try:
                    from email.utils import parsedate_to_datetime

                    parsed_date = parsedate_to_datetime(date_str)
                except Exception:
                    pass

            if parsed_date and parsed_date > after_timestamp:
                emails.append(
                    {
                        "id": msg["id"],
                        "to_email": headers.get("To", ""),
                        "subject": headers.get("Subject", ""),
                        "date": date_str,
                        "snippet": message.get("snippet", ""),
                        "parsed_date": parsed_date,
                    }
                )
        except Exception as exc:
            _log(f"WARNING: Failed to fetch message {msg['id']}: {exc}")
            continue

    # Sort by date ascending
    emails.sort(key=lambda e: e["parsed_date"])
    return emails


def _get_email_body(email_id: str) -> str:
    """Get full email body content.

    Args:
        email_id: Gmail message ID

    Returns:
        Email body text
    """
    from connectonion import Gmail

    gmail = Gmail()
    service = gmail._get_service()

    try:
        message = (
            service.users()
            .messages()
            .get(userId="me", id=email_id, format="full")
            .execute()
        )

        # Extract body from payload
        payload = message.get("payload", {})
        body = _extract_body_from_payload(payload)
        return body
    except Exception as exc:
        _log(f"WARNING: Failed to get body for {email_id}: {exc}")
        return ""


def _extract_body_from_payload(payload: dict) -> str:
    """Extract body text from email payload."""
    import base64
    from html import unescape

    def strip_html(html: str) -> str:
        html = re.sub(
            r"<style[^>]*>.*?</style>", "", html, flags=re.DOTALL | re.IGNORECASE
        )
        html = re.sub(
            r"<script[^>]*>.*?</script>", "", html, flags=re.DOTALL | re.IGNORECASE
        )
        text = re.sub(r"<[^>]+>", "", html)
        text = unescape(text)
        return re.sub(r"\s+", " ", text).strip()

    # Single part email
    if "body" in payload and payload["body"].get("data"):
        data = base64.urlsafe_b64decode(payload["body"]["data"]).decode(
            "utf-8", errors="replace"
        )
        if payload.get("mimeType") == "text/html":
            return strip_html(data)
        return data

    # Multipart email
    if "parts" in payload:
        plain_body = None
        html_body = None
        for part in payload["parts"]:
            mime = part.get("mimeType", "")
            if mime == "text/plain" and part["body"].get("data"):
                plain_body = base64.urlsafe_b64decode(part["body"]["data"]).decode(
                    "utf-8", errors="replace"
                )
            elif mime == "text/html" and part["body"].get("data"):
                html_body = base64.urlsafe_b64decode(part["body"]["data"]).decode(
                    "utf-8", errors="replace"
                )
            elif "parts" in part:
                nested = _extract_body_from_payload(part)
                if nested:
                    return nested
        if plain_body:
            return plain_body
        if html_body:
            return strip_html(html_body)
    return ""


def _group_by_recipient(
    emails: list[dict], self_emails: set[str]
) -> dict[str, list[dict]]:
    """Group sent emails by recipient.

    Args:
        emails: List of sent email dicts
        self_emails: Set of self email addresses to exclude

    Returns:
        Dict mapping recipient email -> list of email dicts
    """
    grouped = defaultdict(list)

    for email in emails:
        to_raw = email.get("to_email", "")
        if not to_raw:
            continue

        # Extract all recipient emails
        recipients = re.findall(r"[\w.+-]+@[\w.-]+\.\w+", to_raw.lower())

        for recipient in recipients:
            # Skip self
            if recipient in self_emails:
                continue
            grouped[recipient].append(email)

    return dict(grouped)


def _analyze_writing_style(
    recipient: str, emails: list[dict], system_prompt_path: str
) -> Optional[WritingStyleProfile]:
    """Analyze writing style for emails to a specific recipient.

    Args:
        recipient: Recipient email address
        emails: List of emails to this recipient
        system_prompt_path: Path to system prompt file

    Returns:
        WritingStyleProfile or None if analysis fails
    """
    # Format emails for LLM input
    email_texts = []
    for i, email in enumerate(emails, 1):
        body = email.get("body", "") or email.get("snippet", "")
        # Limit body length to avoid token overflow
        if len(body) > 1000:
            body = body[:1000] + "..."
        email_texts.append(
            f"--- Email #{i} ---\n"
            f"Date: {email.get('date', '')}\n"
            f"Subject: {email.get('subject', '')}\n"
            f"Content:\n{body}\n"
        )

    emails_content = "\n".join(email_texts)

    llm_input = f"""Analyze the following emails sent to {recipient}:

{emails_content}

Extract the writing style patterns according to the system prompt instructions."""

    try:
        result = llm_do(
            input=llm_input,
            output=WritingStyleProfile,
            system_prompt=str(system_prompt_path),
            model="co/gemini-2.5-flash",
        )
        return result
    except Exception as exc:
        _log(f"WARNING: Failed to analyze style for {recipient}: {exc}")
        return None


def _format_style_profile_markdown(
    recipient: str,
    profile: WritingStyleProfile,
    email_count: int,
    first_date: str,
    last_date: str,
) -> str:
    """Format writing style profile as markdown.

    Args:
        recipient: Recipient email address
        profile: Writing style profile
        email_count: Number of emails analyzed
        first_date: Date of first email
        last_date: Date of last email

    Returns:
        Markdown formatted string
    """
    lines = [
        f"## writing-style:{recipient}",
        "",
        "**Communication Stats:**",
        f"- Total emails analyzed: {email_count}",
        f"- First email: {first_date}",
        f"- Last email: {last_date}",
        "",
        "**Tone:**",
        f"- Formality: {profile.tone.formality}",
        f"- Warmth: {profile.tone.warmth}",
        f"- Humor: {profile.tone.humor}",
        f"- Seriousness: {profile.tone.seriousness}",
        "",
        "**Structure:**",
        f"- Average length: {profile.structure.avg_length} ({profile.structure.avg_word_count} words)",
        f"- Typical greeting: {profile.structure.typical_greeting}",
        f"- Typical closing: {profile.structure.typical_closing}",
        f"- Signature: {profile.structure.signature}",
        "",
        "**Language Patterns:**",
        f"- High-frequency phrases: {', '.join(profile.language.high_frequency_phrases[:5])}",
        f"- Sentence patterns: {'; '.join(profile.language.sentence_patterns[:3])}",
        f"- Vocabulary level: {profile.language.vocabulary_level}",
        "",
    ]

    if profile.example_snippets:
        lines.append("**Example Snippets:**")
        for snippet in profile.example_snippets[:2]:
            # Limit snippet length
            if len(snippet) > 150:
                snippet = snippet[:150] + "..."
            lines.append(f'- "{snippet}"')
        lines.append("")

    return "\n".join(lines)


def _parse_existing_styles(writing_style_content: str) -> dict:
    """Parse existing writing style profiles from markdown content.

    Args:
        writing_style_content: Content of writing_style.md

    Returns:
        Dict with keys: last_check, profiles, processed_ids
    """
    result = {"last_check": None, "profiles": {}, "processed_ids": set()}

    if not writing_style_content:
        return result

    lines = writing_style_content.split("\n")

    # Extract last check timestamp
    for i, line in enumerate(lines):
        if line.strip() == "## writing-style-last-check":
            if i + 1 < len(lines):
                timestamp = lines[i + 1].strip()
                if timestamp:
                    result["last_check"] = timestamp
            break

    # Extract profiles (simplified - just identify which recipients exist)
    for line in lines:
        if line.startswith("## writing-style:"):
            recipient = line.replace("## writing-style:", "").strip()
            result["profiles"][recipient] = True

    return result


def _merge_style_profiles(
    old_profile: Optional[dict],
    new_profile: WritingStyleProfile,
    new_email_count: int,
) -> WritingStyleProfile:
    """Merge old and new style profiles.

    For simplicity, we use the new profile if available.
    In a more sophisticated implementation, we could merge specific fields.

    Args:
        old_profile: Existing profile data (if any)
        new_profile: New profile from LLM analysis
        new_email_count: Number of new emails analyzed

    Returns:
        Merged WritingStyleProfile
    """
    # For now, just return the new profile
    # Future enhancement: merge specific fields based on confidence scores
    return new_profile


# ============================================================================
# Main Logic
# ============================================================================


def main() -> int:
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Extract writing style from sent emails"
    )
    parser.add_argument(
        "--days-back",
        type=int,
        default=30,
        help="Check emails from last N days (default: 30)",
    )
    parser.add_argument(
        "--max-emails-per-recipient",
        type=int,
        default=10,
        help="Maximum emails to analyze per recipient (default: 10)",
    )
    parser.add_argument(
        "--max-recipients",
        type=int,
        default=20,
        help="Maximum number of recipients to analyze (default: 20)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Analyze but don't save to memory",
    )

    args = parser.parse_args()

    _log("Starting writing style extraction...")

    # Initialize paths
    data_dir = PROJECT_ROOT / "data"
    data_dir.mkdir(parents=True, exist_ok=True)

    writing_style_file = data_dir / "writing_style.md"
    memory_file = data_dir / "memory.md"

    # Initialize memory
    memory = Memory(memory_file=str(memory_file))

    # ========================================================================
    # Step 1: Read last check timestamp
    # ========================================================================
    _log("Reading last check timestamp...")

    existing_content = ""
    if writing_style_file.exists():
        existing_content = writing_style_file.read_text(encoding="utf-8")

    existing_styles = _parse_existing_styles(existing_content)
    last_check_str = existing_styles.get("last_check")

    if last_check_str:
        try:
            last_check = datetime.fromisoformat(last_check_str)
            _log(f"Last check: {last_check.isoformat()}")
        except ValueError:
            last_check = datetime.now(timezone.utc) - timedelta(days=args.days_back)
            _log(f"Invalid timestamp, using {args.days_back} days back")
    else:
        last_check = datetime.now(timezone.utc) - timedelta(days=args.days_back)
        _log(f"First run - checking last {args.days_back} days")

    # ========================================================================
    # Step 2: Fetch sent emails
    # ========================================================================
    _log(f"Fetching sent emails (after {last_check.isoformat()})...")
    sent_emails = _fetch_sent_emails(last_check, max_results=500)

    if not sent_emails:
        _log("No sent emails found.")
        return 0

    _log(f"Found {len(sent_emails)} sent emails")

    # ========================================================================
    # Step 3: Group by recipient
    # ========================================================================
    self_emails = _extract_self_emails()
    grouped = _group_by_recipient(sent_emails, self_emails)

    if not grouped:
        _log("No recipients found after filtering self emails.")
        return 0

    # Sort by email count (descending) and limit
    sorted_recipients = sorted(grouped.items(), key=lambda x: len(x[1]), reverse=True)[
        : args.max_recipients
    ]

    _log(f"Analyzing {len(sorted_recipients)} recipients...")

    # ========================================================================
    # Step 4: Analyze writing style for each recipient
    # ========================================================================
    prompt_path = PROJECT_ROOT / "prompts" / "extract_style.md"

    new_profiles = []
    analyzed_count = 0

    for recipient, emails in sorted_recipients:
        _log(f"Analyzing style for {recipient} ({len(emails)} emails)...")

        # Limit emails per recipient
        emails_to_analyze = emails[-args.max_emails_per_recipient :]

        # Get full email bodies for better analysis
        for email in emails_to_analyze:
            if not email.get("body"):
                email["body"] = _get_email_body(email["id"])

        # Analyze style
        profile = _analyze_writing_style(recipient, emails_to_analyze, str(prompt_path))

        if profile:
            # Calculate date range
            dates = [
                e["parsed_date"] for e in emails_to_analyze if e.get("parsed_date")
            ]
            first_date = min(dates).strftime("%Y-%m-%d") if dates else "Unknown"
            last_date = max(dates).strftime("%Y-%m-%d") if dates else "Unknown"

            new_profiles.append(
                {
                    "recipient": recipient,
                    "profile": profile,
                    "email_count": len(emails_to_analyze),
                    "first_date": first_date,
                    "last_date": last_date,
                }
            )
            analyzed_count += 1

        # Limit analysis to avoid excessive LLM calls
        if analyzed_count >= 10:
            _log("Reached analysis limit (10 recipients)")
            break

    _log(f"Analyzed {analyzed_count} recipients")

    # ========================================================================
    # Step 5: Save to writing_style.md
    # ========================================================================
    if args.dry_run:
        _log("DRY RUN - skipping save")
        for p in new_profiles:
            _log(f"  Would save: {p['recipient']}")
    else:
        _log("Saving to writing_style.md...")

        # Build new content
        current_time = datetime.now(timezone.utc)
        output_lines = [
            "## writing-style-last-check",
            "",
            current_time.isoformat(),
            "",
        ]

        # Add existing profiles that weren't re-analyzed
        existing_recipients = set(existing_styles.get("profiles", {}).keys())
        new_recipients = {p["recipient"] for p in new_profiles}

        # Keep existing profiles not in new analysis
        if existing_content:
            for line in existing_content.split("\n"):
                if line.startswith("## writing-style:"):
                    recipient = line.replace("## writing-style:", "").strip()
                    if recipient not in new_recipients:
                        # Keep existing profile
                        output_lines.append(line)
                        # Copy content until next section
                        continue

        # Add new profiles
        for p in new_profiles:
            profile_md = _format_style_profile_markdown(
                p["recipient"],
                p["profile"],
                p["email_count"],
                p["first_date"],
                p["last_date"],
            )
            output_lines.append(profile_md)

        # Write to file
        writing_style_file.write_text("\n".join(output_lines), encoding="utf-8")
        _log(f"Saved {len(new_profiles)} profiles to {writing_style_file}")

    _log("Writing style extraction complete.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
