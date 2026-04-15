from __future__ import annotations

from unittest.mock import patch, MagicMock


class TestGetWritingStyle:
    def test_empty_email_returns_error(self):
        from tools.writing_style import get_writing_style

        result = get_writing_style("")
        assert "Error" in result or "error" in result.lower()

    def test_no_file_returns_default_style(self):
        from tools.writing_style import get_writing_style

        mock_path = MagicMock()
        mock_path.exists.return_value = False

        with patch("tools.writing_style.Path", return_value=mock_path):
            result = get_writing_style("alice@example.com")
        assert "alice@example.com" in result
        assert "professional" in result.lower() or "no writing style" in result.lower()

    def test_no_matching_section_returns_default(self):
        from tools.writing_style import get_writing_style

        mock_path = MagicMock()
        mock_path.exists.return_value = True
        mock_path.read_text.return_value = (
            "## writing-style:bob@example.com\n\nGreeting: Hi Bob\n"
        )

        with patch("tools.writing_style.Path", return_value=mock_path):
            result = get_writing_style("alice@example.com")
        assert "alice@example.com" in result
        assert "professional" in result.lower()

    def test_empty_section_returns_default(self):
        from tools.writing_style import get_writing_style

        content = (
            "## writing-style:alice@example.com\n\n"
            "## writing-style:bob@example.com\n\nGreeting: Hi Bob\n"
        )
        mock_path = MagicMock()
        mock_path.exists.return_value = True
        mock_path.read_text.return_value = content

        with patch("tools.writing_style.Path", return_value=mock_path):
            result = get_writing_style("alice@example.com")
        assert "professional" in result.lower() or "no writing style" in result.lower()
