from __future__ import annotations

from unittest.mock import patch, MagicMock


class TestGetWritingStyle:
    def test_empty_email_returns_error(self):
        from tools.writing_style import get_writing_style

        result = get_writing_style("")
        assert "Error" in result or "error" in result.lower()

