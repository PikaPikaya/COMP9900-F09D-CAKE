from __future__ import annotations

from unittest.mock import MagicMock

import pytest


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

