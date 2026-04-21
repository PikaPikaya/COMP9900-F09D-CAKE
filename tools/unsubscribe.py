"""Unsubscribe tool for email-agent.

Reads List-Unsubscribe / List-Unsubscribe-Post headers from a Gmail message
and executes the appropriate unsubscribe action:

  1. RFC 8058 one-click POST  → sends HTTP POST automatically
  2. mailto: only             → sends an unsubscribe email via Gmail API
  3. HTTP URL only            → returns the URL for the user to visit manually
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from urllib.parse import unquote

import requests


# ---------------------------------------------------------------------------
# Header parsing helpers
# ---------------------------------------------------------------------------


def _parse_list_unsubscribe(header_value: str) -> tuple[list[str], list[str]]:
    """Extract HTTP URLs and mailto addresses from a List-Unsubscribe header.

    Returns:
        (http_urls, mailto_addresses)
    """
    http_urls: list[str] = []
    mailto_addrs: list[str] = []

    for token in re.findall(r"<([^>]+)>", header_value):
        token = token.strip()
        if token.lower().startswith("mailto:"):
            mailto_addrs.append(token[len("mailto:") :].strip())
        elif token.lower().startswith("http"):
            http_urls.append(token)

    return http_urls, mailto_addrs


def _is_one_click(post_header: Optional[str]) -> bool:
    """Return True if List-Unsubscribe-Post signals RFC 8058 one-click."""
    if not post_header:
        return False
    return "List-Unsubscribe=One-Click" in post_header


def _mark_unsubscribed(email_id: str, from_addr: str) -> None:
    """Append [UNSUBSCRIBED YYYY-MM-DD] to matching records in spam_newsletters.md.

    Matches by email_id (first pipe field) or from_addr (second pipe field).
    Skips lines already marked. Silently ignores any I/O errors.
    """
    spam_file = Path("data/spam_newsletters.md")
    if not spam_file.exists():
        return
    try:
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        tag = f"[UNSUBSCRIBED {today}]"
        lines = spam_file.read_text(encoding="utf-8").splitlines(keepends=True)
        updated = []
        for line in lines:
            stripped = line.rstrip("\n")
            if tag not in stripped:
                parts = [p.strip() for p in stripped.split("|")]
                # newsletter-list rows start with TYPE (PROMO/REGULAR), shift index by 1
                id_idx, from_idx = (
                    (1, 2) if parts and parts[0] in ("PROMO", "REGULAR") else (0, 1)
                )
                if len(parts) > from_idx:
                    if parts[id_idx] == email_id or parts[from_idx] == from_addr:
                        stripped = stripped + f" | {tag}"
            updated.append(stripped + "\n")
        spam_file.write_text("".join(updated), encoding="utf-8")
    except OSError:
        pass


# ---------------------------------------------------------------------------
# Public tool
# ---------------------------------------------------------------------------


def unsubscribe_email(email_id: str) -> str:
    """Unsubscribe from a newsletter or mailing list email.

    Reads the List-Unsubscribe header from the specified Gmail message and
    takes the best available action:
    - RFC 8058 one-click (List-Unsubscribe-Post present): sends HTTP POST automatically.
    - mailto: only: sends an unsubscribe email via Gmail.
    - HTTP URL only (no one-click header): returns the URL for manual action.
    - No unsubscribe header: reports that the sender does not support unsubscription.

    Args:
        email_id: Gmail message ID (from search_emails or read_inbox results).

    Returns:
        Plain-text status message describing the action taken or required.
    """
    try:
        from connectonion import Gmail
    except ImportError:
        return "Error: connectonion package not available."

    gmail = Gmail()

    # ---- fetch headers ----
    try:
        service = gmail._get_service()
        msg = (
            service.users()
            .messages()
            .get(
                userId="me",
                id=email_id,
                format="metadata",
                metadataHeaders=[
                    "List-Unsubscribe",
                    "List-Unsubscribe-Post",
                    "From",
                    "Subject",
                ],
            )
            .execute()
        )
    except Exception as exc:
        return f"Error fetching email headers: {exc}"

    headers: dict[str, str] = {
        h["name"]: h["value"] for h in msg.get("payload", {}).get("headers", [])
    }

    from_addr = headers.get("From", "unknown sender")
    subject = headers.get("Subject", "(no subject)")
    unsub_header = headers.get("List-Unsubscribe", "")
    post_header = headers.get("List-Unsubscribe-Post", "")

    if not unsub_header:
        return (
            f"No List-Unsubscribe header found in this email.\n"
            f"From: {from_addr}\n"
            f"Subject: {subject}\n\n"
            "This sender does not support standard unsubscription. "
            "You may need to visit their website or reply manually to opt out."
        )

    http_urls, mailto_addrs = _parse_list_unsubscribe(unsub_header)

    # ---- RFC 8058 one-click POST ----
    if http_urls and _is_one_click(post_header):
        url = http_urls[0]
        try:
            resp = requests.post(
                url,
                data="List-Unsubscribe=One-Click",
                headers={"Content-Type": "application/x-www-form-urlencoded"},
                timeout=15,
            )
            if resp.status_code < 400:
                _mark_unsubscribed(email_id, from_addr)
                return (
                    f"✅ Unsubscribed successfully (RFC 8058 one-click POST).\n"
                    f"From: {from_addr}\n"
                    f"Subject: {subject}\n"
                    f"Endpoint: {url}\n"
                    f"HTTP status: {resp.status_code}"
                )
            else:
                return (
                    f"⚠️ One-click POST returned HTTP {resp.status_code}.\n"
                    f"From: {from_addr}\n"
                    f"URL: {url}\n"
                    "You may need to unsubscribe manually via the link above."
                )
        except requests.RequestException as exc:
            return (
                f"⚠️ One-click POST failed: {exc}\n"
                f"From: {from_addr}\n"
                f"URL: {url}\n"
                "You may need to unsubscribe manually via the link above."
            )

    # ---- mailto unsubscribe ----
    if mailto_addrs and not http_urls:
        to_addr = unquote(mailto_addrs[0])
        # Parse optional subject from mailto (e.g. mailto:unsub@x.com?subject=unsubscribe)
        mailto_subject = "Unsubscribe"
        if "?" in to_addr:
            addr_part, query = to_addr.split("?", 1)
            to_addr = addr_part
            for param in query.split("&"):
                if param.lower().startswith("subject="):
                    mailto_subject = unquote(param[len("subject=") :])
        try:
            gmail.send(
                to=to_addr,
                subject=mailto_subject,
                body="Please unsubscribe me from this mailing list.",
            )
            _mark_unsubscribed(email_id, from_addr)
            return (
                f"✅ Unsubscribe email sent.\n"
                f"To: {to_addr}\n"
                f"Subject: {mailto_subject}\n"
                f"Original sender: {from_addr}"
            )
        except Exception as exc:
            return (
                f"⚠️ Failed to send unsubscribe email: {exc}\n"
                f"Please send an email manually to: {to_addr}"
            )

    # ---- HTTP URL only (no one-click header) ----
    if http_urls:
        url = http_urls[0]
        return (
            f"🔗 This email supports unsubscription via a web link.\n"
            f"From: {from_addr}\n"
            f"Subject: {subject}\n\n"
            f"Please visit the following URL to unsubscribe:\n{url}\n\n"
            "(Automatic POST not attempted — List-Unsubscribe-Post header is absent.)"
        )

    return (
        f"Could not parse a valid unsubscribe target from the header.\n"
        f"Raw List-Unsubscribe: {unsub_header}\n"
        f"From: {from_addr}"
    )
