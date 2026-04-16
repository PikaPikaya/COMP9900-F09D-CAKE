"""Tests for plugins/writing_style.py – _extract_email_from_text,
_is_drafting_email, and remind_writing_style hook."""

from __future__ import annotations

from unittest.mock import MagicMock


# ---------------------------------------------------------------------------
# _extract_email_from_text
# ---------------------------------------------------------------------------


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


# ---------------------------------------------------------------------------
# _is_drafting_email
# ---------------------------------------------------------------------------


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


# ---------------------------------------------------------------------------
# remind_writing_style (plugin hook)
# ---------------------------------------------------------------------------


class TestRemindWritingStyle:
    def _make_agent(self, user_content: str):
        agent = MagicMock()
        agent.current_session = {
            "messages": [
                {"role": "system", "content": "You are an assistant."},
                {"role": "user", "content": user_content},
            ]
        }
        return agent

    def test_injects_reminder_when_drafting(self):
        from plugins.writing_style import remind_writing_style

        agent = self._make_agent("send email to alice@example.com with project update")
        remind_writing_style(agent)
        messages = agent.current_session["messages"]
        # A system reminder should have been inserted before the last user message
        system_msgs = [
            m
            for m in messages
            if m["role"] == "system" and "Writing Style" in m.get("content", "")
        ]
        assert len(system_msgs) == 1

    def test_reminder_contains_email(self):
        from plugins.writing_style import remind_writing_style

        agent = self._make_agent("send email to bob@company.com about deadline")
        remind_writing_style(agent)
        messages = agent.current_session["messages"]
        system_msgs = [
            m
            for m in messages
            if m["role"] == "system" and "Writing Style" in m.get("content", "")
        ]
        assert any("bob@company.com" in m["content"] for m in system_msgs)

    def test_no_injection_when_not_drafting(self):
        from plugins.writing_style import remind_writing_style

        agent = self._make_agent("what is the weather today?")
        remind_writing_style(agent)
        messages = agent.current_session["messages"]
        system_msgs = [m for m in messages if "Writing Style" in m.get("content", "")]
        assert len(system_msgs) == 0

    def test_no_injection_with_empty_messages(self):
        from plugins.writing_style import remind_writing_style

        agent = MagicMock()
        agent.current_session = {"messages": []}
        remind_writing_style(agent)  # should not raise

    def test_generic_reminder_when_no_email_in_text(self):
        from plugins.writing_style import remind_writing_style

        agent = self._make_agent("compose a professional email for the board")
        remind_writing_style(agent)
        messages = agent.current_session["messages"]
        system_msgs = [m for m in messages if "Writing Style" in m.get("content", "")]
        assert len(system_msgs) == 1
        # Should mention extracting recipient email
        assert (
            "recipient" in system_msgs[0]["content"].lower()
            or "email" in system_msgs[0]["content"].lower()
        )
