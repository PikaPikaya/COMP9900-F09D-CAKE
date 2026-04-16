"""Tests for plugins/show_urgency_command.py – handle_show_urgency_command hook."""

from __future__ import annotations

from unittest.mock import MagicMock


def _make_agent(content: str):
    agent = MagicMock()
    agent.current_session = {"messages": [{"role": "user", "content": content}]}
    return agent


class TestHandleShowUrgencyCommand:
    def test_basic_command_rewrites_with_default_limit(self):
        from plugins.show_urgency_command import handle_show_urgency_command

        agent = _make_agent("/show-urgency")
        handle_show_urgency_command(agent)
        content = agent.current_session["messages"][-1]["content"]
        assert "show_urgency_log(limit=10)" in content

    def test_command_with_numeric_arg_uses_that_limit(self):
        from plugins.show_urgency_command import handle_show_urgency_command

        agent = _make_agent("/show-urgency 25")
        handle_show_urgency_command(agent)
        content = agent.current_session["messages"][-1]["content"]
        assert "show_urgency_log(limit=25)" in content

    def test_limit_clamped_to_100(self):
        from plugins.show_urgency_command import handle_show_urgency_command

        agent = _make_agent("/show-urgency 999")
        handle_show_urgency_command(agent)
        content = agent.current_session["messages"][-1]["content"]
        assert "show_urgency_log(limit=100)" in content

    def test_limit_clamped_to_minimum_1(self):
        from plugins.show_urgency_command import handle_show_urgency_command

        agent = _make_agent("/show-urgency 0")
        handle_show_urgency_command(agent)
        content = agent.current_session["messages"][-1]["content"]
        assert "show_urgency_log(limit=1)" in content

    def test_non_numeric_arg_uses_default_limit(self):
        from plugins.show_urgency_command import handle_show_urgency_command

        agent = _make_agent("/show-urgency abc")
        handle_show_urgency_command(agent)
        content = agent.current_session["messages"][-1]["content"]
        assert "show_urgency_log(limit=10)" in content

    def test_unrelated_command_not_rewritten(self):
        from plugins.show_urgency_command import handle_show_urgency_command

        agent = _make_agent("/inbox")
        handle_show_urgency_command(agent)
        content = agent.current_session["messages"][-1]["content"]
        assert content == "/inbox"

    def test_plain_text_not_rewritten(self):
        from plugins.show_urgency_command import handle_show_urgency_command

        agent = _make_agent("show me urgent emails")
        handle_show_urgency_command(agent)
        content = agent.current_session["messages"][-1]["content"]
        assert "show_urgency_log" not in content

    def test_empty_messages_does_not_crash(self):
        from plugins.show_urgency_command import handle_show_urgency_command

        agent = MagicMock()
        agent.current_session = {"messages": []}
        handle_show_urgency_command(agent)  # should not raise

    def test_non_user_role_not_rewritten(self):
        from plugins.show_urgency_command import handle_show_urgency_command

        agent = MagicMock()
        agent.current_session = {
            "messages": [{"role": "assistant", "content": "/show-urgency"}]
        }
        handle_show_urgency_command(agent)
        content = agent.current_session["messages"][-1]["content"]
        assert content == "/show-urgency"

    def test_rewritten_message_instructs_not_to_just_say_completed(self):
        from plugins.show_urgency_command import handle_show_urgency_command

        agent = _make_agent("/show-urgency")
        handle_show_urgency_command(agent)
        content = agent.current_session["messages"][-1]["content"]
        assert "completed" in content.lower() or "result" in content.lower()
