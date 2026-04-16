"""Tests for tools/writing_style.py – get_writing_style."""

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

    def test_matching_section_returned(self):
        from tools.writing_style import get_writing_style

        content = (
            "## writing-style:alice@example.com\n\n"
            "Greeting: Hi Alice\nClosing: Cheers\nTone: casual\n"
        )
        mock_path = MagicMock()
        mock_path.exists.return_value = True
        mock_path.read_text.return_value = content

        with patch("tools.writing_style.Path", return_value=mock_path):
            result = get_writing_style("alice@example.com")
        assert "Hi Alice" in result
        assert "Cheers" in result
        assert "alice@example.com" in result

    def test_email_normalized_to_lowercase(self):
        from tools.writing_style import get_writing_style

        content = "## writing-style:alice@example.com\n\nGreeting: Hi Alice\n"
        mock_path = MagicMock()
        mock_path.exists.return_value = True
        mock_path.read_text.return_value = content

        with patch("tools.writing_style.Path", return_value=mock_path):
            result = get_writing_style("ALICE@EXAMPLE.COM")
        assert "Hi Alice" in result

    def test_name_angle_bracket_format_extracted(self):
        from tools.writing_style import get_writing_style

        content = "## writing-style:alice@example.com\n\nGreeting: Dear Alice\n"
        mock_path = MagicMock()
        mock_path.exists.return_value = True
        mock_path.read_text.return_value = content

        with patch("tools.writing_style.Path", return_value=mock_path):
            result = get_writing_style("Alice Smith <alice@example.com>")
        assert "Dear Alice" in result

    def test_section_stops_at_next_heading(self):
        from tools.writing_style import get_writing_style

        content = (
            "## writing-style:alice@example.com\n\n"
            "Greeting: Hi Alice\n\n"
            "## writing-style:bob@example.com\n\n"
            "Greeting: Hi Bob\n"
        )
        mock_path = MagicMock()
        mock_path.exists.return_value = True
        mock_path.read_text.return_value = content

        with patch("tools.writing_style.Path", return_value=mock_path):
            result = get_writing_style("alice@example.com")
        assert "Hi Alice" in result
        assert "Hi Bob" not in result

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
