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

