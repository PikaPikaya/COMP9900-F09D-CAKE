"""Smoke tests for cron scripts – all external calls (Gmail, LLM, Telegram) are mocked.

These tests verify pure-logic helper functions and that main() entry points
handle edge cases without raising unhandled exceptions.
"""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch


# Make project root importable
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


# ===========================================================================
# cron/detect_urgent_emails.py – pure helpers
# ===========================================================================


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

    def test_is_automated_sender_normal(self):
        from cron.detect_urgent_emails import _is_automated_sender

        assert _is_automated_sender("alice@company.com") is False

    def test_load_self_emails_from_env(self, monkeypatch):
        from cron.detect_urgent_emails import _load_self_emails_from_env

        monkeypatch.setenv("GMAIL_ADDRESS", "me@example.com")
        result = _load_self_emails_from_env()
        assert "me@example.com" in result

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


# ===========================================================================
# cron/extract_writing_style.py – pure helpers
# ===========================================================================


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

    def test_group_by_recipient_basic(self):
        from cron.extract_writing_style import _group_by_recipient

        emails = [
            {"to_email": "alice@example.com", "subject": "Hi", "body": "Hello"},
            {
                "to_email": "alice@example.com",
                "subject": "Follow up",
                "body": "Just checking",
            },
            {
                "to_email": "bob@example.com",
                "subject": "Meeting",
                "body": "Can we meet?",
            },
        ]
        result = _group_by_recipient(emails, self_emails=set())
        assert "alice@example.com" in result
        assert "bob@example.com" in result
        assert len(result["alice@example.com"]) == 2

    def test_group_by_recipient_excludes_self(self):
        from cron.extract_writing_style import _group_by_recipient

        emails = [
            {"to_email": "alice@example.com", "subject": "Hi", "body": "Hello"},
        ]
        result = _group_by_recipient(emails, self_emails={"alice@example.com"})
        assert "alice@example.com" not in result

    def test_format_style_profile_markdown(self):
        from cron.extract_writing_style import (
            ToneAnalysis,
            StructureAnalysis,
            LanguageAnalysis,
            WritingStyleProfile,
            _format_style_profile_markdown,
        )

        profile = WritingStyleProfile(
            tone=ToneAnalysis(
                formality="semi-formal",
                warmth="warm",
                humor="none",
                seriousness="balanced",
            ),
            structure=StructureAnalysis(
                avg_length="medium",
                avg_word_count=120,
                typical_greeting="Hi {name},",
                typical_closing="Best regards,",
                signature="Thanks",
            ),
            language=LanguageAnalysis(
                high_frequency_phrases=["hope this helps", "let me know"],
                sentence_patterns=["short intro", "clear request"],
                vocabulary_level="moderate",
                unique_expressions=["quick sync"],
            ),
            example_snippets=["Hi there, quick update..."],
            confidence="high",
        )
        result = _format_style_profile_markdown(
            "alice@example.com",
            profile,
            email_count=5,
            first_date="2026-04-01",
            last_date="2026-04-10",
        )
        assert "alice@example.com" in result
        assert "Hi {name}," in result
        assert "Best regards," in result


# ===========================================================================
# cron/sync_gmail_inbox.py – pure helpers
# ===========================================================================


class TestSyncGmailInboxHelpers:
    def test_get_existing_emails_no_file(self, tmp_path):
        from cron.sync_gmail_inbox import _get_existing_emails

        result = _get_existing_emails(tmp_path / "nonexistent.csv")
        assert isinstance(result, set)
        assert len(result) == 0

    def test_get_new_contacts_no_file(self, tmp_path):
        from cron.sync_gmail_inbox import _get_new_contacts

        existing = {"old@example.com"}
        result = _get_new_contacts(tmp_path / "contacts.csv", existing)
        assert result == []

    def test_get_new_contacts_with_data(self, tmp_path):
        from cron.sync_gmail_inbox import _get_new_contacts

        csv_file = tmp_path / "contacts.csv"
        csv_file.write_text(
            "email,name\nnew@example.com,New Person\nold@example.com,Old Person\n",
            encoding="utf-8",
        )
        existing = {"old@example.com"}
        result = _get_new_contacts(csv_file, existing)
        assert "new@example.com" in result
        assert "old@example.com" not in result


# ===========================================================================
# main() smoke: no emails → returns 0 without crashing
# ===========================================================================


class TestCronMainSmoke:
    @patch("cron.detect_urgent_emails._fetch_emails_from_gmail", return_value=[])
    def test_detect_urgent_no_emails_exits_zero(self, mock_fetch, tmp_path):
        import cron.detect_urgent_emails as due

        original_argv = sys.argv
        sys.argv = ["detect_urgent_emails.py"]
        try:
            with patch.object(due, "Memory") as MockMem:
                mock_mem = MagicMock()
                mock_mem.read_memory.return_value = (
                    "Memory not found: urgent-log-recent"
                )
                mock_mem.write_memory.return_value = "saved"
                MockMem.return_value = mock_mem
                ret = due.main()
        finally:
            sys.argv = original_argv

        assert ret == 0
