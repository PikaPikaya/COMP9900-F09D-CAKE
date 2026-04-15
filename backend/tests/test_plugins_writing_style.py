from __future__ import annotations

from unittest.mock import MagicMock


class TestExtractEmailFromText:
    def test_extracts_plain_email(self):
        from plugins.writing_style import _extract_email_from_text

        assert (
            _extract_email_from_text("send to alice@example.com today")
            == "alice@example.com"
        )

    def test_returns_none_when_no_email(self):
        from plugins.writing_style import _extract_email_from_text

        assert _extract_email_from_text("no email here") is None

    def test_extracts_first_email_when_multiple(self):
        from plugins.writing_style import _extract_email_from_text

        result = _extract_email_from_text("email alice@a.com and bob@b.com")
        assert result == "alice@a.com"

    def test_normalises_to_lowercase(self):
        from plugins.writing_style import _extract_email_from_text

        result = _extract_email_from_text("send to ALICE@EXAMPLE.COM")
        assert result == "alice@example.com"

