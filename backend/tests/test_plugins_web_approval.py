"""Tests for plugins/web_approval.py – helper functions and approval logic."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

# ---------------------------------------------------------------------------
# _get_description
# ---------------------------------------------------------------------------


class TestGetDescription:
    def test_send_description(self):
        from plugins.web_approval import _get_description

        result = _get_description(
            "send", {"to": "alice@example.com", "subject": "Hello"}
        )
        assert "alice@example.com" in result
        assert "Hello" in result

    def test_reply_description(self):
        from plugins.web_approval import _get_description

        result = _get_description("reply", {"email_id": "msg_001"})
        assert "msg_001" in result

    def test_create_event_description(self):
        from plugins.web_approval import _get_description

        result = _get_description(
            "create_event", {"title": "Standup", "start_time": "09:00"}
        )
        assert "Standup" in result
        assert "09:00" in result

    def test_create_meet_description(self):
        from plugins.web_approval import _get_description

        result = _get_description("create_meet", {"title": "Weekly Sync"})
        assert "Weekly Sync" in result

    def test_update_event_description(self):
        from plugins.web_approval import _get_description

        result = _get_description("update_event", {"event_id": "evt_abc"})
        assert "evt_abc" in result

    def test_delete_event_description(self):
        from plugins.web_approval import _get_description

        result = _get_description("delete_event", {"event_id": "evt_xyz"})
        assert "evt_xyz" in result

    def test_unknown_tool_returns_generic(self):
        from plugins.web_approval import _get_description

        result = _get_description("some_unknown_tool", {})
        assert "some_unknown_tool" in result


# ---------------------------------------------------------------------------
# _send_email_draft_preview
# ---------------------------------------------------------------------------


class TestSendEmailDraftPreview:
    def test_send_preview_contains_to_and_subject(self):
        from plugins.web_approval import _send_email_draft_preview

        io = MagicMock()
        _send_email_draft_preview(
            io,
            "send",
            {"to": "bob@example.com", "subject": "Project Update", "body": "Hi Bob!"},
        )
        io.send.assert_called_once()
        payload = io.send.call_args[0][0]
        assert payload["type"] == "assistant"
        assert "bob@example.com" in payload["content"]
        assert "Project Update" in payload["content"]
        assert "Hi Bob!" in payload["content"]

    def test_send_preview_includes_cc_and_bcc_when_present(self):
        from plugins.web_approval import _send_email_draft_preview

        io = MagicMock()
        _send_email_draft_preview(
            io,
            "send",
            {
                "to": "a@b.com",
                "cc": "cc@b.com",
                "bcc": "bcc@b.com",
                "subject": "Sub",
                "body": "Body",
            },
        )
        payload = io.send.call_args[0][0]["content"]
        assert "cc@b.com" in payload
        assert "bcc@b.com" in payload

    def test_reply_preview(self):
        from plugins.web_approval import _send_email_draft_preview

        io = MagicMock()
        _send_email_draft_preview(
            io, "reply", {"email_id": "msg_999", "body": "Thanks!"}
        )
        payload = io.send.call_args[0][0]
        assert "msg_999" in payload["content"]
        assert "Thanks!" in payload["content"]


# ---------------------------------------------------------------------------
# _send_calendar_preview
# ---------------------------------------------------------------------------


class TestSendCalendarPreview:
    def test_create_event_preview(self):
        from plugins.web_approval import _send_calendar_preview

        io = MagicMock()
        _send_calendar_preview(
            io,
            "create_event",
            {
                "title": "Sprint Review",
                "start_time": "2026-04-10T14:00:00",
                "end_time": "2026-04-10T15:00:00",
                "description": "Quarterly review",
            },
        )
        payload = io.send.call_args[0][0]
        assert payload["type"] == "calendar_event_preview"
        assert payload["action"] == "create"
        assert payload["title"] == "Sprint Review"

    def test_create_meet_preview(self):
        from plugins.web_approval import _send_calendar_preview

        io = MagicMock()
        _send_calendar_preview(
            io, "create_meet", {"title": "Sync", "duration": "30min"}
        )
        payload = io.send.call_args[0][0]
        assert payload["action"] == "create_meet"

    def test_update_event_preview(self):
        from plugins.web_approval import _send_calendar_preview

        io = MagicMock()
        _send_calendar_preview(io, "update_event", {"event_id": "evt_01"})
        payload = io.send.call_args[0][0]
        assert payload["action"] == "update"

    def test_delete_event_preview(self):
        from plugins.web_approval import _send_calendar_preview

        io = MagicMock()
        _send_calendar_preview(io, "delete_event", {"event_id": "evt_02"})
        payload = io.send.call_args[0][0]
        assert payload["action"] == "delete"
        assert payload["event_id"] == "evt_02"


# ---------------------------------------------------------------------------
# require_frontend_approval
# ---------------------------------------------------------------------------


class TestRequireFrontendApproval:
    def _make_agent(self, tool_name, approved=True, io=True):
        agent = MagicMock()
        agent.current_session = {
            "pending_tool": {"name": tool_name, "arguments": {"to": "x@y.com"}}
        }
        if io:
            agent.io = MagicMock()
            agent.io.receive.return_value = {"approved": approved}
        else:
            agent.io = None
        return agent

    def test_non_sensitive_tool_skipped(self):
        from plugins.web_approval import require_frontend_approval

        agent = MagicMock()
        agent.current_session = {
            "pending_tool": {"name": "read_inbox", "arguments": {}}
        }
        agent.io = MagicMock()
        require_frontend_approval(agent)
        agent.io.send.assert_not_called()

    def test_no_pending_tool_skipped(self):
        from plugins.web_approval import require_frontend_approval

        agent = MagicMock()
        agent.current_session = {"pending_tool": None}
        agent.io = MagicMock()
        require_frontend_approval(agent)
        agent.io.send.assert_not_called()

    def test_no_io_skips_approval(self):
        from plugins.web_approval import require_frontend_approval

        agent = self._make_agent("send", io=False)
        # Should not raise even for a write tool in non-web mode
        require_frontend_approval(agent)

    def test_approved_does_not_raise(self):
        from plugins.web_approval import require_frontend_approval

        agent = self._make_agent("send", approved=True)
        require_frontend_approval(agent)  # should not raise

    def test_reject_hard_raises(self):
        from plugins.web_approval import require_frontend_approval

        agent = self._make_agent("send", approved=False)
        agent.io.receive.return_value = {
            "approved": False,
            "mode": "reject_hard",
            "feedback": "No thanks",
        }
        with pytest.raises(ValueError, match="rejected"):
            require_frontend_approval(agent)

    def test_reject_explain_raises(self):
        from plugins.web_approval import require_frontend_approval

        agent = self._make_agent("send", approved=False)
        agent.io.receive.return_value = {
            "approved": False,
            "mode": "reject_explain",
            "feedback": "Why?",
        }
        with pytest.raises(ValueError, match="explanation"):
            require_frontend_approval(agent)

    def test_io_closed_raises(self):
        from plugins.web_approval import require_frontend_approval

        agent = self._make_agent("send")
        agent.io.receive.return_value = {"type": "io_closed"}
        with pytest.raises(ValueError, match="closed"):
            require_frontend_approval(agent)


# ---------------------------------------------------------------------------
# EMAIL_WRITE_TOOLS / CALENDAR_WRITE_TOOLS sets
# ---------------------------------------------------------------------------


class TestToolSets:
    def test_email_write_tools_defined(self):
        from plugins.web_approval import EMAIL_WRITE_TOOLS

        assert "send" in EMAIL_WRITE_TOOLS
        assert "reply" in EMAIL_WRITE_TOOLS

    def test_calendar_write_tools_defined(self):
        from plugins.web_approval import CALENDAR_WRITE_TOOLS

        assert "create_event" in CALENDAR_WRITE_TOOLS
        assert "delete_event" in CALENDAR_WRITE_TOOLS

    def test_frontend_approval_tools_union(self):
        from plugins.web_approval import (
            FRONTEND_APPROVAL_TOOLS,
            EMAIL_WRITE_TOOLS,
            CALENDAR_WRITE_TOOLS,
        )

        assert EMAIL_WRITE_TOOLS <= FRONTEND_APPROVAL_TOOLS
        assert CALENDAR_WRITE_TOOLS <= FRONTEND_APPROVAL_TOOLS
