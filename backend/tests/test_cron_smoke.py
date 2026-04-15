from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch


# Make project root importable
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
class TestDetectUrgentHelpers:
    def test_extract_email_candidates_plain(self):
        from cron.detect_urgent_emails import _extract_email_candidates

        result = _extract_email_candidates("Contact us at support@example.com today")
        assert "support@example.com" in result

    def test_extract_email_candidates_empty(self):
        from cron.detect_urgent_emails import _extract_email_candidates

        assert _extract_email_candidates("") == []
        assert _extract_email_candidates(None) == []

    def test_extract_email_candidates_angle_bracket(self):
        from cron.detect_urgent_emails import _extract_email_candidates

        result = _extract_email_candidates("Alice Smith <alice@example.com>")
        assert "alice@example.com" in result

    def test_parse_email_date_rfc2822(self):
        from cron.detect_urgent_emails import _parse_email_date

        dt = _parse_email_date("Tue, 24 Mar 2026 01:50:51 +0000")
        assert dt is not None
        assert dt.year == 2026

    def test_parse_email_date_iso(self):
        from cron.detect_urgent_emails import _parse_email_date

        dt = _parse_email_date("2026-03-24T01:50:51+00:00")
        assert dt is not None
        assert dt.month == 3


    def test_extract_sender_email_plain(self):
        from cron.detect_urgent_emails import _extract_sender_email
