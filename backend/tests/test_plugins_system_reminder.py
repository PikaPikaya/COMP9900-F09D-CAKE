from __future__ import annotations

from unittest.mock import MagicMock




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

