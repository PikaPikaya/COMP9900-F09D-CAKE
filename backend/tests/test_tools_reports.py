"""Tests for tools/urgency_log.py, tools/weekly_summary.py,
tools/meeting_summary.py, and tools/spam_report.py."""

from __future__ import annotations


# ===========================================================================
# tools/urgency_log.py
# ===========================================================================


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


class TestShowUrgencyLog:
    def test_no_memory_file_returns_error(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        from tools import urgency_log

        monkeypatch.setattr(urgency_log, "Path", lambda p: tmp_path / p)

        import tools.urgency_log as ul

        # Patch the path inside the module
        result = ul.show_urgency_log()
        assert "not found" in result.lower() or "does not exist" in result.lower()

    def test_missing_key_returns_message(self, tmp_path):
        mem = tmp_path / "memory.md"
        mem.write_text("## other-key\n\nsome data\n")

        import tools.urgency_log as ul
        from unittest.mock import patch

        with patch.object(ul, "Path", return_value=mem):
            # Patch inside the function
            pass

        # Direct approach: write to expected location and patch Path
        from unittest.mock import patch, MagicMock

        mock_path = MagicMock()
        mock_path.exists.return_value = True
        mock_path.read_text.return_value = "## other-key\n\nstuff\n"

        with patch("tools.urgency_log.Path", return_value=mock_path):
            result = ul.show_urgency_log()
        assert "not found" in result.lower() or "no" in result.lower()

    def test_shows_entries_parsed_correctly(self):
        from unittest.mock import patch, MagicMock
        import tools.urgency_log as ul

        content = (
            "## urgent-log-recent\n\n"
            "2026-04-01 10:00 | High priority | Subject: Budget approval needed\n"
            "2026-04-02 11:00 | Deadline | Subject: Project due Friday\n"
        )
        mock_path = MagicMock()
        mock_path.exists.return_value = True
        mock_path.read_text.return_value = content

        with patch("tools.urgency_log.Path", return_value=mock_path):
            result = ul.show_urgency_log(limit=10)

        assert "Budget approval needed" in result or "High priority" in result

    def test_limit_clamped_to_max(self):
        from unittest.mock import patch, MagicMock
        import tools.urgency_log as ul

        entries = "\n".join(
            f"2026-04-{i:02d} | reason{i} | snippet{i}" for i in range(1, 20)
        )
        content = f"## urgent-log-recent\n\n{entries}\n"
        mock_path = MagicMock()
        mock_path.exists.return_value = True
        mock_path.read_text.return_value = content

        with patch("tools.urgency_log.Path", return_value=mock_path):
            result = ul.show_urgency_log(limit=150)  # should be clamped to 100
        # Just verify it doesn't crash and returns something
        assert isinstance(result, str)

    def test_limit_zero_uses_default(self):
        from unittest.mock import patch, MagicMock
        import tools.urgency_log as ul

        mock_path = MagicMock()
        mock_path.exists.return_value = True
        mock_path.read_text.return_value = "## urgent-log-recent\n\n"

        with patch("tools.urgency_log.Path", return_value=mock_path):
            result = ul.show_urgency_log(limit=0)
        assert isinstance(result, str)


# ===========================================================================
# tools/weekly_summary.py
# ===========================================================================


class TestShowWeeklySummary:
    def test_no_memory_file_returns_message(self):
        from unittest.mock import patch, MagicMock
        import tools.weekly_summary as ws

        mock_path = MagicMock()
        mock_path.exists.return_value = False

        with patch("tools.weekly_summary.Path", return_value=mock_path):
            result = ws.show_weekly_summary()
        assert "not found" in result.lower() or "does not exist" in result.lower()

    def test_missing_weekly_key_returns_message(self):
        from unittest.mock import patch, MagicMock
        import tools.weekly_summary as ws

        mock_path = MagicMock()
        mock_path.exists.return_value = True
        mock_path.read_text.return_value = "## other-key\n\nstuff\n"

        with patch("tools.weekly_summary.Path", return_value=mock_path):
            result = ws.show_weekly_summary()
        assert "not been generated" in result.lower() or "not found" in result.lower()

    def test_returns_weekly_block_when_found(self):
        from unittest.mock import patch, MagicMock
        import tools.weekly_summary as ws
        from datetime import datetime

        now = datetime.now()
        year, week, _ = now.isocalendar()
        key = f"weekly-stats-{year}-w{week:02d}"

        content = f"## {key}\n\n**Emails:** 42\n**Urgent:** 3\n"
        mock_path = MagicMock()
        mock_path.exists.return_value = True
        mock_path.read_text.return_value = content

        with patch("tools.weekly_summary.Path", return_value=mock_path):
            result = ws.show_weekly_summary()
        assert "42" in result
        assert key in result


# ===========================================================================
# tools/meeting_summary.py  – internal helpers
# ===========================================================================


class TestMeetingHelpers:
    def test_parse_iso_valid(self):
        from tools.meeting_summary import _parse_iso

        dt = _parse_iso("2026-04-10T14:00:00+00:00")
        assert dt is not None
        assert dt.year == 2026

    def test_parse_iso_z_suffix(self):
        from tools.meeting_summary import _parse_iso

        dt = _parse_iso("2026-04-10T14:00:00Z")
        assert dt is not None

    def test_parse_iso_none(self):
        from tools.meeting_summary import _parse_iso

        assert _parse_iso(None) is None
        assert _parse_iso("not-a-date") is None

    def test_ensure_utc_naive(self):
        from tools.meeting_summary import _ensure_utc
        from datetime import datetime

        naive = datetime(2026, 4, 10, 14, 0, 0)
        result = _ensure_utc(naive)
        assert result.tzinfo is not None

    def test_fmt_dt_valid(self):
        from tools.meeting_summary import _fmt_dt

        result = _fmt_dt("2026-04-10T14:00:00+00:00")
        assert "Apr" in result
        assert "14:00" in result

    def test_fmt_dt_none(self):
        from tools.meeting_summary import _fmt_dt

        assert _fmt_dt(None) == ""

    def test_parse_events_json_empty(self):
        from tools.meeting_summary import _parse_events_json

        events, err = _parse_events_json("")
        assert events == []
        assert err == ""

    def test_parse_events_json_valid_json(self):
        from tools.meeting_summary import _parse_events_json
        import json

        data = [{"title": "Meeting A", "start_time": "2026-04-10T14:00:00+00:00"}]
        events, err = _parse_events_json(json.dumps(data))
        assert len(events) == 1
        assert events[0]["title"] == "Meeting A"
        assert err == ""

    def test_parse_events_yaml_like(self):
        from tools.meeting_summary import _parse_events_json

        block = (
            "event_id: email_abc\ntitle: Test Meeting\nstart_time: 2026-04-10T14:00:00+00:00\n"
            "---\n"
            "event_id: email_def\ntitle: Another\nstart_time: 2026-04-11T10:00:00+00:00\n"
        )
        events, err = _parse_events_json(block)
        assert len(events) == 2
        assert err == ""

    def test_parse_conflicts_json_empty(self):
        from tools.meeting_summary import _parse_conflicts_json

        conflicts, err = _parse_conflicts_json("")
        assert conflicts == []

    def test_filter_future_events_removes_past(self):
        from tools.meeting_summary import _filter_future_events

        events = [
            {"start_time": "2000-01-01T00:00:00+00:00"},  # past
            {"start_time": "2099-01-01T00:00:00+00:00"},  # future
        ]
        result = _filter_future_events(events)
        assert len(result) == 1
        assert "2099" in result[0]["start_time"]

    def test_filter_future_unparseable_kept(self):
        from tools.meeting_summary import _filter_future_events

        events = [{"date_mentioned": "sometime"}]
        result = _filter_future_events(events)
        assert len(result) == 1


class TestMeetingSummary:
    def test_no_file_returns_message(self):
        from unittest.mock import patch, MagicMock
        from tools.meeting_summary import meeting_summary

        mock_path = MagicMock()
        mock_path.exists.return_value = False

        with patch("tools.meeting_summary.Path", return_value=mock_path):
            result = meeting_summary()
        assert "no schedule data" in result.lower()

    def test_empty_data_returns_no_events_message(self):
        from unittest.mock import patch, MagicMock
        from tools.meeting_summary import meeting_summary

        content = (
            "## last-check-timestamp\n\n2026-04-10T10:00:00+00:00\n\n"
            "## events-pending\n\n\n\n"
            "## conflicts-detected\n\n\n"
        )
        mock_path = MagicMock()
        mock_path.exists.return_value = True
        mock_path.read_text.return_value = content

        with patch("tools.meeting_summary.Path", return_value=mock_path):
            result = meeting_summary()
        assert isinstance(result, str)

    def test_conflicts_shown_in_detailed_mode(self):
        from unittest.mock import patch, MagicMock
        from tools.meeting_summary import meeting_summary
        import json

        events = [{"title": "Team Standup", "start_time": "2099-04-10T14:00:00+00:00"}]
        conflicts = [
            {
                "conflict_id": "conf_001",
                "severity": "high",
                "conflict_type": "time_overlap",
                "ev1_title": "Team Standup",
                "ev1_time": "2099-04-10T14:00:00+00:00",
                "ev2_title": "Client Demo",
                "ev2_time": "2099-04-10T14:30:00+00:00",
                "reason": "30 min overlap",
            }
        ]

        content = (
            "## last-check-timestamp\n\n2026-04-10T10:00:00+00:00\n\n"
            f"## events-pending\n\n{json.dumps(events)}\n\n"
            f"## conflicts-detected\n\n{json.dumps(conflicts)}\n"
        )
        mock_path = MagicMock()
        mock_path.exists.return_value = True
        mock_path.read_text.return_value = content

        with patch("tools.meeting_summary.Path", return_value=mock_path):
            result = meeting_summary()
        assert "Team Standup" in result
        assert "High" in result or "high" in result.lower()

    def test_no_conflicts_brief_mode(self):
        from unittest.mock import patch, MagicMock
        from tools.meeting_summary import meeting_summary
        import json

        events = [{"title": "Weekly Review", "start_time": "2099-04-10T10:00:00+00:00"}]
        content = (
            "## last-check-timestamp\n\n2026-04-10T10:00:00+00:00\n\n"
            f"## events-pending\n\n{json.dumps(events)}\n\n"
            "## conflicts-detected\n\n\n"
        )
        mock_path = MagicMock()
        mock_path.exists.return_value = True
        mock_path.read_text.return_value = content

        with patch("tools.meeting_summary.Path", return_value=mock_path):
            result = meeting_summary()
        assert "Weekly Review" in result
        assert "No schedule conflicts" in result or "All clear" in result


# ===========================================================================
# tools/spam_report.py – internal helpers + public function
# ===========================================================================


class TestSpamHelpers:
    def test_fmt_timestamp_valid(self):
        from tools.spam_report import _fmt_timestamp

        result = _fmt_timestamp("2026-04-10T14:00:00+00:00")
        assert "2026-04-10" in result
        assert "UTC" in result

    def test_fmt_timestamp_invalid(self):
        from tools.spam_report import _fmt_timestamp

        result = _fmt_timestamp("not-a-date")
        assert result == "not-a-date"

    def test_parse_spam_records(self):
        from tools.spam_report import _parse_spam_records

        block = "id001 | spam@bad.com | Free money | 2026-04-01 | high | promotional keyword"
        records = _parse_spam_records(block)
        assert len(records) == 1
        assert records[0]["from"] == "spam@bad.com"
        assert records[0]["confidence"] == "high"

    def test_parse_spam_records_skips_short_lines(self):
        from tools.spam_report import _parse_spam_records

        block = "id001 | spam@bad.com | subject"  # only 3 parts
        records = _parse_spam_records(block)
        assert records == []

    def test_parse_newsletter_records(self):
        from tools.spam_report import _parse_newsletter_records

        block = "PROMO | id002 | news@letter.com | Sale Today | 2026-04-01 | medium | sale keywords"
        records = _parse_newsletter_records(block)
        assert len(records) == 1
        assert records[0]["type"] == "PROMO"
        assert records[0]["from"] == "news@letter.com"

    def test_parse_newsletter_skips_short_lines(self):
        from tools.spam_report import _parse_newsletter_records

        records = _parse_newsletter_records("PROMO | id | sender")
        assert records == []


class TestShowSpamNewsletters:
    def test_no_file_returns_message(self):
        from unittest.mock import patch, MagicMock
        import tools.spam_report as sr

        mock_path = MagicMock()
        mock_path.exists.return_value = False

        with patch("tools.spam_report.Path", return_value=mock_path):
            result = sr.show_spam_newsletters()
        assert "no spam" in result.lower()

    def test_no_spam_or_newsletters_all_clear(self):
        from unittest.mock import patch, MagicMock
        import tools.spam_report as sr

        content = "## last-scan-timestamp\n\n2026-04-10T10:00:00+00:00\n\n## spam-list\n\n\n\n## newsletter-list\n\n\n"
        mock_path = MagicMock()
        mock_path.exists.return_value = True
        mock_path.read_text.return_value = content

        with patch("tools.spam_report.Path", return_value=mock_path):
            result = sr.show_spam_newsletters()
        assert (
            "no spam" in result.lower()
            or "all clear" in result.lower()
            or "No spam" in result
        )

    def test_spam_entries_displayed(self):
        from unittest.mock import patch, MagicMock
        import tools.spam_report as sr

        content = (
            "## last-scan-timestamp\n\n2026-04-10T10:00:00+00:00\n\n"
            "## spam-list\n\n"
            "id001 | bad@spam.com | Win a prize | 2026-04-01 | high | keyword match\n\n"
            "## newsletter-list\n\n\n"
        )
        mock_path = MagicMock()
        mock_path.exists.return_value = True
        mock_path.read_text.return_value = content

        with patch("tools.spam_report.Path", return_value=mock_path):
            result = sr.show_spam_newsletters()
        assert "bad@spam.com" in result or "Win a prize" in result

    def test_limit_clamped(self):
        from unittest.mock import patch, MagicMock
        import tools.spam_report as sr

        mock_path = MagicMock()
        mock_path.exists.return_value = True
        mock_path.read_text.return_value = "## last-scan-timestamp\n\n2026-04-10T10:00:00+00:00\n\n## spam-list\n\n\n## newsletter-list\n\n\n"

        with patch("tools.spam_report.Path", return_value=mock_path):
            # limit > 50 should be clamped
            result = sr.show_spam_newsletters(limit=200)
        assert isinstance(result, str)

    def test_newsletter_promo_vs_regular_counts(self):
        from unittest.mock import patch, MagicMock
        import tools.spam_report as sr

        content = (
            "## last-scan-timestamp\n\n2026-04-10T10:00:00+00:00\n\n"
            "## spam-list\n\n\n\n"
            "## newsletter-list\n\n"
            "PROMO | id1 | promo@shop.com | Big Sale | 2026-04-01 | high | sale\n"
            "REGULAR | id2 | news@daily.com | Daily Digest | 2026-04-01 | medium | newsletter\n"
        )
        mock_path = MagicMock()
        mock_path.exists.return_value = True
        mock_path.read_text.return_value = content

        with patch("tools.spam_report.Path", return_value=mock_path):
            result = sr.show_spam_newsletters()
        assert "Promotional" in result or "promo@shop.com" in result
        assert "Regular" in result or "news@daily.com" in result
