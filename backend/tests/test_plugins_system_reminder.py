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

