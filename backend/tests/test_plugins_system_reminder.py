"""Tests for plugins/system_reminder.py – frontmatter parsing, pattern matching,
reminder lookup, and injection logic."""

from __future__ import annotations

from unittest.mock import MagicMock


# ---------------------------------------------------------------------------
# _parse_frontmatter
# ---------------------------------------------------------------------------


class TestParseFrontmatter:
    def test_parses_valid_frontmatter(self):
        from plugins.system_reminder import _parse_frontmatter

        text = "---\nname: test-reminder\ntriggers: []\n---\nBody content here"
        meta, body = _parse_frontmatter(text)
        assert meta["name"] == "test-reminder"
        assert "Body content here" in body

    def test_no_frontmatter_returns_empty_meta(self):
        from plugins.system_reminder import _parse_frontmatter

        text = "Just some plain text"
        meta, body = _parse_frontmatter(text)
        assert meta == {}
        assert body == text

    def test_incomplete_frontmatter_returns_empty_meta(self):
        from plugins.system_reminder import _parse_frontmatter

        text = "---\nname: test\n"  # no closing ---
        meta, body = _parse_frontmatter(text)
        assert meta == {}

    def test_body_stripped(self):
        from plugins.system_reminder import _parse_frontmatter

        text = "---\nname: x\n---\n\n  Body here  "
        _, body = _parse_frontmatter(text)
        assert body == "Body here"


# ---------------------------------------------------------------------------
# _matches_pattern
# ---------------------------------------------------------------------------


class TestMatchesPattern:
    def test_exact_match(self):
        from plugins.system_reminder import _matches_pattern

        assert _matches_pattern("run", "run") is True

    def test_glob_wildcard(self):
        from plugins.system_reminder import _matches_pattern

        assert _matches_pattern("*.py", "agent.py") is True
        assert _matches_pattern("*.py", "agent.txt") is False

    def test_list_of_patterns(self):
        from plugins.system_reminder import _matches_pattern

        assert _matches_pattern(["*.py", "*.md"], "README.md") is True
        assert _matches_pattern(["*.py", "*.md"], "image.png") is False

    def test_empty_pattern_returns_false(self):
        from plugins.system_reminder import _matches_pattern

        assert _matches_pattern("", "anything") is False

    def test_empty_value_returns_false(self):
        from plugins.system_reminder import _matches_pattern

        assert _matches_pattern("*.py", "") is False

    def test_none_pattern_returns_false(self):
        from plugins.system_reminder import _matches_pattern

        assert _matches_pattern(None, "something") is False


# ---------------------------------------------------------------------------
# _load_reminders
# ---------------------------------------------------------------------------


class TestLoadReminders:
    def test_loads_from_directory(self, tmp_path):
        from plugins.system_reminder import _load_reminders

        reminder_file = tmp_path / "test.md"
        reminder_file.write_text(
            "---\nname: my-reminder\ntriggers:\n  - tool: run_shell\n---\nRemember this!\n",
            encoding="utf-8",
        )
        reminders = _load_reminders(tmp_path)
        assert "my-reminder" in reminders
        assert "Remember this!" in reminders["my-reminder"]["content"]

    def test_empty_directory_returns_empty(self, tmp_path):
        from plugins.system_reminder import _load_reminders

        reminders = _load_reminders(tmp_path)
        assert reminders == {}

    def test_nonexistent_directory_returns_empty(self, tmp_path):
        from plugins.system_reminder import _load_reminders

        reminders = _load_reminders(tmp_path / "no_such_dir")
        assert reminders == {}

    def test_file_without_name_skipped(self, tmp_path):
        from plugins.system_reminder import _load_reminders

        (tmp_path / "unnamed.md").write_text("---\ntriggers: []\n---\nBody\n")
        reminders = _load_reminders(tmp_path)
        assert reminders == {}


# ---------------------------------------------------------------------------
# _find_reminder
# ---------------------------------------------------------------------------


class TestFindReminder:
    def _make_reminders(self, tool=None, path_pattern=None, command_pattern=None):
        triggers = [{}]
        if tool:
            triggers[0]["tool"] = tool
        if path_pattern:
            triggers[0]["path_pattern"] = path_pattern
        if command_pattern:
            triggers[0]["command_pattern"] = command_pattern
        return {
            "test-reminder": {
                "content": "Reminder: ${tool_name} used on ${file_path}",
                "triggers": triggers,
            }
        }

    def test_matches_by_tool_name(self):
        from plugins.system_reminder import _find_reminder

        reminders = self._make_reminders(tool="run_shell")
        result = _find_reminder(reminders, "run_shell", {})
        assert result is not None
        assert "run_shell" in result

    def test_no_match_returns_none(self):
        from plugins.system_reminder import _find_reminder

        reminders = self._make_reminders(tool="run_shell")
        result = _find_reminder(reminders, "read_file", {})
        assert result is None

    def test_matches_path_pattern(self):
        from plugins.system_reminder import _find_reminder

        reminders = self._make_reminders(path_pattern="*.py")
        result = _find_reminder(reminders, "any_tool", {"path": "agent.py"})
        assert result is not None

    def test_path_mismatch_returns_none(self):
        from plugins.system_reminder import _find_reminder

        reminders = self._make_reminders(path_pattern="*.py")
        result = _find_reminder(reminders, "any_tool", {"path": "file.txt"})
        assert result is None

    def test_tool_and_path_both_required(self):
        from plugins.system_reminder import _find_reminder

        reminders = self._make_reminders(tool="write_file", path_pattern="*.md")
        # tool matches but path doesn't
        result = _find_reminder(reminders, "write_file", {"path": "x.py"})
        assert result is None
        # both match
        result = _find_reminder(reminders, "write_file", {"path": "README.md"})
        assert result is not None

    def test_placeholder_substitution(self):
        from plugins.system_reminder import _find_reminder

        reminders = self._make_reminders(tool="edit")
        result = _find_reminder(reminders, "edit", {"path": "myfile.py"})
        assert "edit" in result
        assert "myfile.py" in result


# ---------------------------------------------------------------------------
# inject_reminder (plugin hook)
# ---------------------------------------------------------------------------


class TestInjectReminder:
    def _make_agent(self, tool_name="run_shell", args=None, reminders=None):
        agent = MagicMock()
        agent.current_session = {
            "trace": [{"type": "tool_result", "name": tool_name, "args": args or {}}],
            "messages": [
                {"role": "user", "content": "do something"},
                {"role": "tool", "content": "tool output"},
            ],
        }

        if reminders is not None:
            agent._reminders = reminders
        return agent

    def test_injects_reminder_into_last_tool_message(self, tmp_path):
        from plugins.system_reminder import inject_reminder
        import plugins.system_reminder as sr

        reminders = {
            "my-reminder": {
                "content": "INJECTED REMINDER",
                "triggers": [{"tool": "run_shell"}],
            }
        }

        agent = MagicMock()
        agent.current_session = {
            "trace": [{"type": "tool_result", "name": "run_shell", "args": {}}],
            "messages": [
                {"role": "user", "content": "do something"},
                {"role": "tool", "content": "original output"},
            ],
        }

        original_reminders = sr._REMINDERS
        sr._REMINDERS = reminders
        try:
            inject_reminder(agent)
        finally:
            sr._REMINDERS = original_reminders

        tool_msg = agent.current_session["messages"][-1]
        assert "INJECTED REMINDER" in tool_msg["content"]

    def test_no_trace_does_nothing(self):
        from plugins.system_reminder import inject_reminder

        agent = MagicMock()
        agent.current_session = {"trace": [], "messages": []}
        inject_reminder(agent)  # should not raise

    def test_last_trace_not_tool_result_does_nothing(self):
        from plugins.system_reminder import inject_reminder
        import plugins.system_reminder as sr

        agent = MagicMock()
        agent.current_session = {
            "trace": [{"type": "tool_call", "name": "run_shell", "args": {}}],
            "messages": [{"role": "tool", "content": "output"}],
        }

        original = sr._REMINDERS
        sr._REMINDERS = {
            "r": {"content": "REMINDER", "triggers": [{"tool": "run_shell"}]}
        }
        try:
            inject_reminder(agent)
        finally:
            sr._REMINDERS = original

        assert "REMINDER" not in agent.current_session["messages"][-1]["content"]

    def test_no_matching_reminder_leaves_message_unchanged(self):
        from plugins.system_reminder import inject_reminder
        import plugins.system_reminder as sr

        agent = MagicMock()
        agent.current_session = {
            "trace": [{"type": "tool_result", "name": "unknown_tool", "args": {}}],
            "messages": [{"role": "tool", "content": "original"}],
        }

        original = sr._REMINDERS
        sr._REMINDERS = {}
        try:
            inject_reminder(agent)
        finally:
            sr._REMINDERS = original

        assert agent.current_session["messages"][-1]["content"] == "original"
