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

