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


class TestSyncInboxSubprocess:
    def _make_root(self, tmp_path: Path) -> Path:
        """Create a fake cron/sync_gmail_inbox.py so the path check passes."""
        cron = tmp_path / "cron"
        cron.mkdir()
        (cron / "sync_gmail_inbox.py").write_text("# stub")
        return tmp_path

    @patch("tools.sync_inbox._project_root")
    @patch("tools.sync_inbox.subprocess.run")
    def test_timeout_returns_error(self, mock_run, mock_root, tmp_path):
        mock_root.return_value = self._make_root(tmp_path)
        mock_run.side_effect = subprocess.TimeoutExpired(cmd="x", timeout=300)

        result = sync_inbox(timeout_seconds=300)
        assert "timed out" in result.lower()
        assert "300" in result

    @patch("tools.sync_inbox._project_root")
    @patch("tools.sync_inbox.subprocess.run")
    def test_nonzero_returncode_returns_error(self, mock_run, mock_root, tmp_path):
        mock_root.return_value = self._make_root(tmp_path)
        proc = MagicMock()
        proc.returncode = 1
        proc.stdout = ""
        proc.stderr = "ERROR: auth failed"
        mock_run.return_value = proc

        result = sync_inbox()
        assert "exited with code 1" in result.lower() or "sync script" in result.lower()

    @patch("tools.sync_inbox._project_root")
    @patch("tools.sync_inbox.subprocess.run")
    def test_generic_exception_returns_error(self, mock_run, mock_root, tmp_path):
        mock_root.return_value = self._make_root(tmp_path)
        mock_run.side_effect = OSError("disk error")

        result = sync_inbox()
        assert "sync failed" in result.lower()

