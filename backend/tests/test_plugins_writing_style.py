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


class TestIsDraftingEmail:
    def _msgs(self, *contents):
        return [{"role": "user", "content": c} for c in contents]

    def test_send_email_keyword_detected(self):
        from plugins.writing_style import _is_drafting_email

        msgs = self._msgs("send email to alice@example.com about the update")
        is_drafting, email = _is_drafting_email(msgs)
        assert is_drafting is True
        assert email == "alice@example.com"

    def test_draft_keyword_detected(self):
        from plugins.writing_style import _is_drafting_email

        msgs = self._msgs("draft a message for bob@company.com")
        is_drafting, email = _is_drafting_email(msgs)
        assert is_drafting is True

    def test_reply_keyword_detected(self):
        from plugins.writing_style import _is_drafting_email

        msgs = self._msgs("reply to this email from carol@example.com")
        is_drafting, email = _is_drafting_email(msgs)
        assert is_drafting is True

    def test_no_email_keyword_not_drafting(self):
        from plugins.writing_style import _is_drafting_email

        msgs = self._msgs("what is the weather today?")
        is_drafting, email = _is_drafting_email(msgs)
        assert is_drafting is False
        assert email is None

    def test_empty_messages_not_drafting(self):
        from plugins.writing_style import _is_drafting_email

        is_drafting, email = _is_drafting_email([])
        assert is_drafting is False

    def test_non_user_role_ignored(self):
        from plugins.writing_style import _is_drafting_email

        msgs = [{"role": "assistant", "content": "send email to alice@example.com"}]
        is_drafting, _ = _is_drafting_email(msgs)
        assert is_drafting is False

    def test_drafting_without_email_in_text(self):
        from plugins.writing_style import _is_drafting_email

        msgs = self._msgs("compose a message for the team")
        is_drafting, email = _is_drafting_email(msgs)
        assert is_drafting is True
        assert email is None

