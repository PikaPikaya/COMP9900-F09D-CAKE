from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch


# Make project root importable
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
class TestDetectUrgentHelpers:
    def test_extract_email_candidates_plain(self):
        from cron.detect_urgent_emails import _extract_email_candidates

        result = _extract_email_candidates("Contact us at support@example.com today")
        assert "support@example.com" in result

    def test_extract_email_candidates_empty(self):
        from cron.detect_urgent_emails import _extract_email_candidates

        assert _extract_email_candidates("") == []
        assert _extract_email_candidates(None) == []

    def test_extract_email_candidates_angle_bracket(self):
        from cron.detect_urgent_emails import _extract_email_candidates

        result = _extract_email_candidates("Alice Smith <alice@example.com>")
        assert "alice@example.com" in result

    def test_parse_email_date_rfc2822(self):
        from cron.detect_urgent_emails import _parse_email_date

        dt = _parse_email_date("Tue, 24 Mar 2026 01:50:51 +0000")
        assert dt is not None
        assert dt.year == 2026

    def test_parse_email_date_iso(self):
        from cron.detect_urgent_emails import _parse_email_date

        dt = _parse_email_date("2026-03-24T01:50:51+00:00")
        assert dt is not None
        assert dt.month == 3

    def test_parse_email_date_none(self):
        from cron.detect_urgent_emails import _parse_email_date

        assert _parse_email_date("") is None
        assert _parse_email_date(None) is None

    def test_parse_email_date_invalid(self):
        from cron.detect_urgent_emails import _parse_email_date

        assert _parse_email_date("not-a-date") is None

    def test_is_automated_sender_noreply(self):
        from cron.detect_urgent_emails import _is_automated_sender

        assert _is_automated_sender("noreply@company.com") is True

    def test_load_self_emails_empty_env(self, monkeypatch):
        from cron.detect_urgent_emails import _load_self_emails_from_env

        monkeypatch.delenv("GMAIL_ADDRESS", raising=False)
        monkeypatch.delenv("GOOGLE_EMAIL", raising=False)
        result = _load_self_emails_from_env()
        assert isinstance(result, set)

    def test_filter_emails_excludes_self_sent(self):
        from cron.detect_urgent_emails import _filter_emails_for_urgency

        self_emails = {"me@example.com"}
        emails = [
            {"from_email": "me@example.com", "subject": "To myself"},
            {"from_email": "boss@company.com", "subject": "Important"},
        ]
        kept, stats = _filter_emails_for_urgency(emails, self_emails)
        assert len(kept) == 1
        assert kept[0]["subject"] == "Important"

    def test_filter_emails_excludes_automated(self):
        from cron.detect_urgent_emails import _filter_emails_for_urgency

        emails = [
            {"from_email": "noreply@newsletter.com", "subject": "Sale"},
            {"from_email": "colleague@company.com", "subject": "Meeting"},
        ]
        kept, stats = _filter_emails_for_urgency(emails, set())
        subjects = [e["subject"] for e in kept]
        assert "Meeting" in subjects
        assert "Sale" not in subjects

    def test_utc_now_line_contains_utc(self):
        from cron.detect_urgent_emails import _utc_now_line

        line = _utc_now_line()
        assert "UTC" in line

    def test_utc_now_line_fixed_time(self):
        from cron.detect_urgent_emails import _utc_now_line

        t = datetime(2026, 4, 10, 14, 5, 0, tzinfo=timezone.utc)
        line = _utc_now_line(t)
        assert "2026-04-10" in line

    def test_escape_telegram_html(self):
        from cron.detect_urgent_emails import _escape_telegram_html

        result = _escape_telegram_html("<b>Hello & World</b>")
        assert "&lt;" in result
        assert "&gt;" in result
        assert "&amp;" in result

    def test_extract_sender_email(self):
        from cron.detect_urgent_emails import _extract_sender_email

        result = _extract_sender_email("Alice <alice@example.com>")
        assert result == "alice@example.com"

    def test_extract_sender_email_plain(self):
        from cron.detect_urgent_emails import _extract_sender_email

        result = _extract_sender_email("alice@example.com")
        assert result == "alice@example.com"


class TestExtractWritingStyleHelpers:
    def test_extract_email_address_angle_bracket(self):
        from cron.extract_writing_style import _extract_email_address

        result = _extract_email_address("Alice <alice@example.com>")
        assert result == "alice@example.com"

    def test_extract_email_address_plain(self):
        from cron.extract_writing_style import _extract_email_address

        result = _extract_email_address("ALICE@EXAMPLE.COM")
        assert result == "alice@example.com"

    def test_extract_email_address_empty(self):
        from cron.extract_writing_style import _extract_email_address

        assert _extract_email_address("") == ""

    def test_extract_self_emails_from_env(self, monkeypatch):
        from cron.extract_writing_style import _extract_self_emails

        monkeypatch.setenv("GMAIL_ADDRESS", "me@example.com")
        result = _extract_self_emails()
        assert "me@example.com" in result

    def test_parse_existing_styles_empty(self):
        from cron.extract_writing_style import _parse_existing_styles

        result = _parse_existing_styles("")
        assert isinstance(result, dict)

    def test_parse_existing_styles_with_content(self):
        from cron.extract_writing_style import _parse_existing_styles

        content = (
            "## writing-style:bob@example.com\n\n"
            "greeting: Hi Bob\nclosing: Cheers\n\n"
            "## writing-style:alice@example.com\n\n"
            "greeting: Dear Alice\nclosing: Best\n"
        )
        result = _parse_existing_styles(content)
        assert "bob@example.com" in result["profiles"]
        assert "alice@example.com" in result["profiles"]
