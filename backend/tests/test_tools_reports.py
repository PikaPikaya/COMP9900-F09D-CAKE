from __future__ import annotations


class TestExtractKeyBlockUrgency:
    def test_extracts_block_between_headings(self):
        from tools.urgency_log import _extract_key_block

        text = "## urgent-log-recent\n\ncontent here\n\n## other\n\nother content"
        result = _extract_key_block(text, "urgent-log-recent")
        assert "content here" in result
        assert "other content" not in result

    def test_returns_empty_for_missing_key(self):
        from tools.urgency_log import _extract_key_block

        result = _extract_key_block("## something\n\ndata", "nonexistent")
        assert result == ""


