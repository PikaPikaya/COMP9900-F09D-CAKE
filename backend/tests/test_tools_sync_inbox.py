from __future__ import annotations
import subprocess
from pathlib import Path
from unittest.mock import MagicMock, patch
from tools.sync_inbox import _extract, sync_inbox

class TestExtract:
    def test_returns_match(self):
        assert _extract(r"Synced (\d+) emails", "Synced 42 emails") == "42"

    def test_returns_none_on_no_match(self):
        assert _extract(r"Synced (\d+) emails", "nothing here") is None

    def test_case_insensitive(self):
        assert _extract(r"synced (\d+)", "SYNCED 7 things") == "7"

class TestSyncInboxScriptMissing:
    @patch("tools.sync_inbox._project_root")
    def test_returns_error_when_script_missing(self, mock_root, tmp_path):
        mock_root.return_value = tmp_path  # no script inside
        result = sync_inbox()
        assert "missing script" in result.lower() or "sync failed" in result.lower()

