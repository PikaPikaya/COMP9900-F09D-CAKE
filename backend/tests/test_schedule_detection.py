"""
Unit tests for cron/detect_schedule_conflicts.py

Tests cover:
  - Time conflict detection logic (overlap, buffer-zone, no conflict)
  - Same-day deadline accumulation
  - Memory serialisation helpers
  - Expired-event cleanup
  - Section parsing utilities

Run:
    pytest tests/test_schedule_detection.py -v
    pytest tests/test_schedule_detection.py -v -m "not real_api"
"""

from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

# ---------------------------------------------------------------------------
# Make the project root importable
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from cron.detect_schedule_conflicts import (  # noqa: E402
    ExtractedEvent,
    _build_conflict,
    _conflict_id,
    _conflict_to_md,
    _detect_conflicts,
    _ensure_utc,
    _event_to_md,
    _format_conflict_telegram,
    _parse_conflict_ids_from_memory,
    _parse_event_ids_from_memory,
    _parse_iso,
    _read_section,
    _rebuild_meetings_md,
    _remove_expired_events,
    _times_conflict,
    _utc_now_line,
)


# ===========================================================================
# Fixtures
# ===========================================================================


def _dt(iso: str) -> datetime:
    """Shortcut: parse ISO string to UTC datetime."""
    return datetime.fromisoformat(iso).replace(tzinfo=timezone.utc)


def _make_event(
    *,
    email_id: str = "abc123",
    title: str = "Test Meeting",
    has_specific_time: bool = True,
    start_time: str | None = "2026-04-10T14:00:00+00:00",
    end_time: str | None = "2026-04-10T15:00:00+00:00",
    date_mentioned: str | None = None,
    is_recurring: bool = False,
) -> ExtractedEvent:
    return ExtractedEvent(
        source_email_id=email_id,
        from_email="Sender <sender@example.com>",
        subject="Test Subject",
        title=title,
        has_specific_time=has_specific_time,
        start_time=start_time,
        end_time=end_time,
        date_mentioned=date_mentioned,
        description="A test event",
        is_recurring=is_recurring,
    )


def _make_cal_event(
    *,
    cal_id: str = "cal_xyz",
    title: str = "Existing Meeting",
    start_iso: str = "2026-04-10T14:30:00+00:00",
    end_iso: str = "2026-04-10T15:30:00+00:00",
    is_all_day: bool = False,
) -> dict:
    return {
        "cal_id": cal_id,
        "title": title,
        "start_dt": _parse_iso(start_iso),
        "end_dt": _parse_iso(end_iso),
        "location": "",
        "attendees": [],
        "is_all_day": is_all_day,
    }


# ===========================================================================
# _times_conflict
# ===========================================================================


class TestTimesConflict:
    def test_direct_overlap_detected(self):
        """Two events that directly overlap → time_overlap."""
        # A: 14:00-15:00   B: 14:30-15:30  → 30-min overlap
        ctype, mins = _times_conflict(
            _dt("2026-04-10T14:00:00+00:00"),
            _dt("2026-04-10T15:00:00+00:00"),
            _dt("2026-04-10T14:30:00+00:00"),
            _dt("2026-04-10T15:30:00+00:00"),
            buffer_minutes=30,
        )
        assert ctype == "time_overlap"
        assert mins == 30

    def test_full_containment_detected(self):
        """Event B is fully inside event A → time_overlap."""
        # A: 13:00-16:00   B: 14:00-15:00
        ctype, mins = _times_conflict(
            _dt("2026-04-10T13:00:00+00:00"),
            _dt("2026-04-10T16:00:00+00:00"),
            _dt("2026-04-10T14:00:00+00:00"),
            _dt("2026-04-10T15:00:00+00:00"),
            buffer_minutes=30,
        )
        assert ctype == "time_overlap"
        assert mins == 60

    def test_buffer_zone_conflict(self):
        """Gap between events smaller than buffer → buffer_zone_conflict."""
        # A: 14:00-15:00   B: 15:10-16:00  gap=10 min, buffer=30 min
        ctype, gap = _times_conflict(
            _dt("2026-04-10T14:00:00+00:00"),
            _dt("2026-04-10T15:00:00+00:00"),
            _dt("2026-04-10T15:10:00+00:00"),
            _dt("2026-04-10T16:00:00+00:00"),
            buffer_minutes=30,
        )
        assert ctype == "buffer_zone_conflict"
        assert gap == 10

    def test_no_conflict_large_gap(self):
        """Gap larger than buffer → no conflict."""
        # A: 14:00-15:00   B: 16:00-17:00  gap=60 min, buffer=30 min
        ctype, _ = _times_conflict(
            _dt("2026-04-10T14:00:00+00:00"),
            _dt("2026-04-10T15:00:00+00:00"),
            _dt("2026-04-10T16:00:00+00:00"),
            _dt("2026-04-10T17:00:00+00:00"),
            buffer_minutes=30,
        )
        assert ctype == ""

    def test_exact_boundary_no_conflict(self):
        """Events that are exactly `buffer` minutes apart → no conflict."""
        # A: 14:00-15:00   B: 15:30-16:30  gap=30 min == buffer (not <)
        ctype, _ = _times_conflict(
            _dt("2026-04-10T14:00:00+00:00"),
            _dt("2026-04-10T15:00:00+00:00"),
            _dt("2026-04-10T15:30:00+00:00"),
            _dt("2026-04-10T16:30:00+00:00"),
            buffer_minutes=30,
        )
        assert ctype == ""

    def test_zero_buffer_only_overlaps_flagged(self):
        """With buffer=0, buffer-zone conflicts are not raised."""
        # A: 14:00-15:00   B: 15:10-16:00  gap=10 min, buffer=0
        ctype, _ = _times_conflict(
            _dt("2026-04-10T14:00:00+00:00"),
            _dt("2026-04-10T15:00:00+00:00"),
            _dt("2026-04-10T15:10:00+00:00"),
            _dt("2026-04-10T16:00:00+00:00"),
            buffer_minutes=0,
        )
        assert ctype == ""

    def test_adjacent_events_no_gap(self):
        """Events back-to-back with 0 gap and buffer > 0 → buffer_zone_conflict."""
        # A: 14:00-15:00   B: 15:00-16:00  gap=0 min, buffer=30 min
        ctype, gap = _times_conflict(
            _dt("2026-04-10T14:00:00+00:00"),
            _dt("2026-04-10T15:00:00+00:00"),
            _dt("2026-04-10T15:00:00+00:00"),
            _dt("2026-04-10T16:00:00+00:00"),
            buffer_minutes=30,
        )
        assert ctype == "buffer_zone_conflict"
        assert gap == 0


# ===========================================================================
# _detect_conflicts
# ===========================================================================


class TestDetectConflicts:
    _NOW = _dt("2026-04-02T10:00:00+00:00")

    def test_overlap_produces_high_conflict(self):
        """Direct overlap between email event and calendar event → severity=high."""
        ev = _make_event(
            start_time="2026-04-10T14:00:00+00:00",
            end_time="2026-04-10T15:00:00+00:00",
        )
        cal = _make_cal_event(
            start_iso="2026-04-10T14:30:00+00:00",
            end_iso="2026-04-10T15:30:00+00:00",
        )
        conflicts = _detect_conflicts([ev], [cal], buffer_minutes=30, today=self._NOW)
        assert len(conflicts) == 1
        c = conflicts[0]
        assert c["conflict_type"] == "time_overlap"
        assert c["severity"] == "high"

    def test_buffer_zone_produces_medium_conflict(self):
        """Events with gap < buffer → buffer_zone_conflict, severity=medium."""
        ev = _make_event(
            start_time="2026-04-10T14:00:00+00:00",
            end_time="2026-04-10T15:00:00+00:00",
        )
        cal = _make_cal_event(
            start_iso="2026-04-10T15:15:00+00:00",
            end_iso="2026-04-10T16:15:00+00:00",
        )
        conflicts = _detect_conflicts([ev], [cal], buffer_minutes=30, today=self._NOW)
        assert len(conflicts) == 1
        assert conflicts[0]["conflict_type"] == "buffer_zone_conflict"
        assert conflicts[0]["severity"] == "medium"

    def test_no_conflict_with_sufficient_gap(self):
        """No conflict when gap ≥ buffer."""
        ev = _make_event(
            start_time="2026-04-10T14:00:00+00:00",
            end_time="2026-04-10T15:00:00+00:00",
        )
        cal = _make_cal_event(
            start_iso="2026-04-10T16:00:00+00:00",
            end_iso="2026-04-10T17:00:00+00:00",
        )
        conflicts = _detect_conflicts([ev], [cal], buffer_minutes=30, today=self._NOW)
        assert conflicts == []

    def test_same_day_deadline_pair_flagged(self):
        """Two date-only events on the same day → same_day_multiple_deadlines."""
        ev1 = _make_event(
            email_id="e1",
            title="Deadline A",
            has_specific_time=False,
            start_time=None,
            end_time=None,
            date_mentioned="Friday (2026-04-05)",
        )
        ev2 = _make_event(
            email_id="e2",
            title="Deadline B",
            has_specific_time=False,
            start_time=None,
            end_time=None,
            date_mentioned="Friday (2026-04-05)",
        )
        conflicts = _detect_conflicts(
            [ev1, ev2], [], buffer_minutes=30, today=self._NOW
        )
        assert len(conflicts) == 1
        assert conflicts[0]["conflict_type"] == "same_day_multiple_deadlines"
        assert conflicts[0]["severity"] == "medium"

    def test_single_deadline_no_conflict(self):
        """Single date-only event → no conflict."""
        ev = _make_event(
            has_specific_time=False,
            start_time=None,
            end_time=None,
            date_mentioned="Friday (2026-04-05)",
        )
        conflicts = _detect_conflicts([ev], [], buffer_minutes=30, today=self._NOW)
        assert conflicts == []

    def test_all_day_cal_event_same_day_flagged(self):
        """Timed email event on same day as all-day calendar event → same_day_overlap."""
        ev = _make_event(
            start_time="2026-04-10T14:00:00+00:00",
            end_time="2026-04-10T15:00:00+00:00",
        )
        cal = _make_cal_event(
            start_iso="2026-04-10T00:00:00+00:00",
            end_iso="2026-04-10T23:59:00+00:00",
            is_all_day=True,
        )
        conflicts = _detect_conflicts([ev], [cal], buffer_minutes=30, today=self._NOW)
        assert len(conflicts) == 1
        assert conflicts[0]["conflict_type"] == "same_day_overlap"
        assert conflicts[0]["severity"] == "low"

    def test_no_duplicate_conflicts(self):
        """Same pair of events produces only one conflict record."""
        ev = _make_event(
            start_time="2026-04-10T14:00:00+00:00",
            end_time="2026-04-10T15:00:00+00:00",
        )
        cal = _make_cal_event(
            start_iso="2026-04-10T14:00:00+00:00",
            end_iso="2026-04-10T15:00:00+00:00",
        )
        conflicts = _detect_conflicts([ev], [cal], buffer_minutes=30, today=self._NOW)
        # Run detection twice on the same pair; each call should yield 1 conflict
        assert len(conflicts) == 1


# ===========================================================================
# Memory helpers
# ===========================================================================


class TestMemoryHelpers:
    def test_event_to_md_contains_required_fields(self):
        ev = _make_event()
        md = _event_to_md(ev, "2026-04-02T10:00:00+00:00")
        assert "event_id: email_abc123" in md
        assert "source_email_id: abc123" in md
        assert "title: Test Meeting" in md
        assert "has_specific_time: true" in md
        assert "start_time: 2026-04-10T14:00:00+00:00" in md
        assert "extracted_at:" in md

    def test_event_to_md_no_time_fields(self):
        ev = _make_event(
            has_specific_time=False,
            start_time=None,
            end_time=None,
            date_mentioned="Friday (2026-04-05)",
        )
        md = _event_to_md(ev, "2026-04-02T10:00:00+00:00")
        assert "date_mentioned: Friday (2026-04-05)" in md
        assert "start_time:" not in md

    def test_conflict_to_md_contains_required_fields(self):
        c = _build_conflict(
            conflict_id="conf_test01",
            detected_at="2026-04-02T10:00:00+00:00",
            severity="high",
            conflict_type="time_overlap",
            ev1_id="email_e1",
            ev1_title="Meeting A",
            ev1_time="2026-04-10T14:00:00+00:00",
            ev2_id="cal_xyz",
            ev2_title="Meeting B",
            ev2_time="2026-04-10T14:30:00+00:00",
            overlap_minutes=30,
            buffer_used=None,
            reason="Events overlap by 30 min",
        )
        md = _conflict_to_md(c)
        assert "conflict_id: conf_test01" in md
        assert "severity: high" in md
        assert "conflict_type: time_overlap" in md
        assert "overlap_duration: 30 minutes" in md
        assert "notified_telegram: false" in md

    def test_parse_event_ids(self):
        body = (
            "event_id: email_aaa\nsome: field\n---\nevent_id: email_bbb\nother: field"
        )
        ids = _parse_event_ids_from_memory(body)
        assert "email_aaa" in ids
        assert "email_bbb" in ids

    def test_parse_conflict_ids(self):
        body = "conflict_id: conf_abc\nstuff\n---\nconflict_id: conf_def\nmore"
        ids = _parse_conflict_ids_from_memory(body)
        assert "conf_abc" in ids
        assert "conf_def" in ids

    def test_read_section_extracts_body(self):
        content = (
            "## first-key\n\nsome content here\n\n## second-key\n\nother content\n"
        )
        body = _read_section(content, "first-key")
        assert "some content here" in body
        assert "second-key" not in body

    def test_read_section_missing_key(self):
        content = "## existing-key\n\ndata\n"
        body = _read_section(content, "nonexistent-key")
        assert body == ""

    def test_rebuild_meetings_md_order(self):
        sections = {
            "last-check-timestamp": "2026-04-02T10:00:00+00:00",
            "events-pending": "event data here",
            "conflicts-detected": "conflict data here",
            "notified-conflict-ids": "conf_abc\nconf_def",
        }
        content = _rebuild_meetings_md(sections)
        assert content.index("last-check-timestamp") < content.index("events-pending")
        assert content.index("events-pending") < content.index("conflicts-detected")
        assert content.index("conflicts-detected") < content.index(
            "notified-conflict-ids"
        )


# ===========================================================================
# Expiry cleanup
# ===========================================================================


class TestRemoveExpiredEvents:
    _NOW = datetime(2026, 4, 10, 12, 0, 0, tzinfo=timezone.utc)

    def test_past_event_removed(self):
        body = "event_id: email_old\nstart_time: 2026-04-05T14:00:00+00:00\ntitle: Old Meeting"
        cleaned, removed = _remove_expired_events(body, self._NOW)
        assert removed == 1
        assert cleaned.strip() == ""

    def test_future_event_kept(self):
        body = "event_id: email_future\nstart_time: 2026-04-20T14:00:00+00:00\ntitle: Future Meeting"
        cleaned, removed = _remove_expired_events(body, self._NOW)
        assert removed == 0
        assert "email_future" in cleaned

    def test_expired_date_mentioned_removed(self):
        body = "event_id: email_deadline\ndate_mentioned: Friday (2026-04-05)\ntitle: Old Deadline"
        cleaned, removed = _remove_expired_events(body, self._NOW)
        assert removed == 1

    def test_future_date_mentioned_kept(self):
        body = "event_id: email_deadline\ndate_mentioned: Monday (2026-04-20)\ntitle: Future Deadline"
        cleaned, removed = _remove_expired_events(body, self._NOW)
        assert removed == 0
        assert "email_deadline" in cleaned

    def test_multiple_records_selective_cleanup(self):
        sep = "\n---\n"
        body = sep.join(
            [
                "event_id: email_old\nstart_time: 2026-04-05T14:00:00+00:00\ntitle: Past",
                "event_id: email_future\nstart_time: 2026-04-20T14:00:00+00:00\ntitle: Future",
            ]
        )
        cleaned, removed = _remove_expired_events(body, self._NOW)
        assert removed == 1
        assert "email_future" in cleaned
        assert "email_old" not in cleaned


# ===========================================================================
# Conflict ID determinism
# ===========================================================================


class TestConflictId:
    def test_same_inputs_same_id(self):
        id1 = _conflict_id("email_a", "cal_b", "20260402")
        id2 = _conflict_id("email_a", "cal_b", "20260402")
        assert id1 == id2

    def test_different_inputs_different_ids(self):
        id1 = _conflict_id("email_a", "cal_b", "20260402")
        id2 = _conflict_id("email_a", "cal_c", "20260402")
        assert id1 != id2

    def test_id_has_conf_prefix(self):
        cid = _conflict_id("e1", "e2", "20260402")
        assert cid.startswith("conf_")


# ===========================================================================
# Telegram formatting
# ===========================================================================


class TestTelegramFormat:
    def test_format_includes_severity_and_titles(self):
        c = _build_conflict(
            conflict_id="conf_abc",
            detected_at="2026-04-02T10:00:00+00:00",
            severity="high",
            conflict_type="time_overlap",
            ev1_id="e1",
            ev1_title="Morning Standup",
            ev1_time="2026-04-10T09:00:00+00:00",
            ev2_id="cal1",
            ev2_title="Client Call",
            ev2_time="2026-04-10T09:30:00+00:00",
            overlap_minutes=30,
            buffer_used=None,
            reason="Events overlap by 30 min",
        )
        msg = _format_conflict_telegram(c)
        assert "Morning Standup" in msg
        assert "Client Call" in msg
        assert "HIGH" in msg
        assert "conf_abc" in msg

    def test_html_characters_escaped(self):
        c = _build_conflict(
            conflict_id="conf_esc",
            detected_at="2026-04-02T10:00:00+00:00",
            severity="medium",
            conflict_type="buffer_zone_conflict",
            ev1_id="e1",
            ev1_title="Meeting <A> & B",
            ev1_time="14:00",
            ev2_id="c1",
            ev2_title="Call",
            ev2_time="14:20",
            overlap_minutes=None,
            buffer_used=30,
            reason="Gap < buffer",
        )
        msg = _format_conflict_telegram(c)
        assert "<A>" not in msg  # angle brackets escaped
        assert "&lt;A&gt;" in msg
        assert "&amp;" in msg


# ===========================================================================
# UTC now line
# ===========================================================================


class TestUtcNowLine:
    def test_format_contains_utc(self):
        line = _utc_now_line()
        assert "UTC" in line

    def test_fixed_time_formatting(self):
        t = datetime(2026, 4, 10, 14, 5, 0, tzinfo=timezone.utc)
        line = _utc_now_line(t)
        assert "2026-04-10" in line
        assert "Friday" in line
        assert "PM" in line


# ===========================================================================
# Integration-level smoke test (no real API calls)
# ===========================================================================


class TestMainFlow:
    """Smoke tests with mocked Gmail / Calendar / LLM / Memory / Telegram."""

    @patch("cron.detect_schedule_conflicts._send_telegram", return_value=True)
    @patch("cron.detect_schedule_conflicts._fetch_calendar_events", return_value=[])
    @patch("cron.detect_schedule_conflicts._extract_events_with_llm")
    @patch("cron.detect_schedule_conflicts._fetch_emails_since")
    def test_no_emails_exits_cleanly(
        self, mock_fetch, mock_llm, mock_cal, mock_tg, tmp_path
    ):
        """When no new emails arrive, script should exit 0 without errors."""
        import cron.detect_schedule_conflicts as dsc

        mock_fetch.return_value = []

        original_file = dsc.MEETINGS_MEMORY_FILE
        dsc.MEETINGS_MEMORY_FILE = tmp_path / "meetings.md"
        try:
            with patch.object(dsc, "Memory") as MockMem:
                mock_mem_instance = MagicMock()
                mock_mem_instance.read_memory.return_value = (
                    "Memory not found: last-check-timestamp"
                )
                mock_mem_instance.write_memory.return_value = "Memory saved"
                MockMem.return_value = mock_mem_instance

                result = (
                    dsc.main.__wrapped__() if hasattr(dsc.main, "__wrapped__") else None
                )
                # Call through sys.argv mock
                import sys as _sys

                old_argv = _sys.argv
                _sys.argv = ["detect_schedule_conflicts.py"]
                try:
                    ret = dsc.main()
                    assert ret == 0
                finally:
                    _sys.argv = old_argv
        finally:
            dsc.MEETINGS_MEMORY_FILE = original_file

        mock_llm.assert_not_called()
        mock_tg.assert_not_called()

    @patch("cron.detect_schedule_conflicts._send_telegram", return_value=True)
    @patch("cron.detect_schedule_conflicts._fetch_calendar_events")
    @patch("cron.detect_schedule_conflicts._extract_events_with_llm")
    @patch("cron.detect_schedule_conflicts._fetch_emails_since")
    def test_conflict_triggers_telegram(
        self, mock_fetch, mock_llm, mock_cal, mock_tg, tmp_path
    ):
        """When LLM returns an event that conflicts with calendar, Telegram is called."""
        import cron.detect_schedule_conflicts as dsc

        # Fake one email
        mock_fetch.return_value = [
            {
                "id": "email_001",
                "thread_id": "t1",
                "from_email": "Boss <boss@example.com>",
                "to_email": "me@example.com",
                "subject": "Team Meeting",
                "date": "Thu, 10 Apr 2026 14:00:00 +0000",
                "snippet": "Meeting at 2pm",
                "parsed_date": datetime(2026, 4, 10, 14, 0, tzinfo=timezone.utc),
            }
        ]

        # LLM returns one extracted event
        from cron.detect_schedule_conflicts import ExtractedEvent

        mock_llm.return_value = [
            ExtractedEvent(
                source_email_id="email_001",
                from_email="Boss <boss@example.com>",
                subject="Team Meeting",
                title="Team Meeting at 2pm",
                has_specific_time=True,
                start_time="2026-04-10T14:00:00+00:00",
                end_time="2026-04-10T15:00:00+00:00",
                description="Team meeting",
            )
        ]

        # Calendar has a conflicting event
        mock_cal.return_value = [
            {
                "cal_id": "cal_001",
                "title": "Client Demo",
                "start_dt": datetime(2026, 4, 10, 14, 30, tzinfo=timezone.utc),
                "end_dt": datetime(2026, 4, 10, 15, 30, tzinfo=timezone.utc),
                "location": "",
                "attendees": [],
                "is_all_day": False,
            }
        ]

        original_file = dsc.MEETINGS_MEMORY_FILE
        dsc.MEETINGS_MEMORY_FILE = tmp_path / "meetings.md"
        try:
            with patch.object(dsc, "Memory") as MockMem:
                mock_mem_instance = MagicMock()
                mock_mem_instance.read_memory.return_value = (
                    "Memory not found: last-check-timestamp"
                )
                mock_mem_instance.write_memory.return_value = "Memory saved"
                MockMem.return_value = mock_mem_instance

                import sys as _sys

                old_argv = _sys.argv
                _sys.argv = ["detect_schedule_conflicts.py"]
                try:
                    ret = dsc.main()
                    assert ret == 0
                finally:
                    _sys.argv = old_argv
        finally:
            dsc.MEETINGS_MEMORY_FILE = original_file

        # Telegram should have been called for the conflict
        mock_tg.assert_called_once()

    @patch("cron.detect_schedule_conflicts._send_telegram", return_value=True)
    @patch("cron.detect_schedule_conflicts._fetch_calendar_events", return_value=[])
    @patch("cron.detect_schedule_conflicts._extract_events_with_llm")
    @patch("cron.detect_schedule_conflicts._fetch_emails_since")
    def test_dry_run_skips_memory_write(
        self, mock_fetch, mock_llm, mock_cal, mock_tg, tmp_path
    ):
        """With --dry-run, memory is NOT written and Telegram is NOT sent."""
        import cron.detect_schedule_conflicts as dsc

        mock_fetch.return_value = [
            {
                "id": "email_dry",
                "thread_id": "t1",
                "from_email": "someone@example.com",
                "to_email": "me@example.com",
                "subject": "Dry run test",
                "date": "Fri, 10 Apr 2026 14:00:00 +0000",
                "snippet": "Meeting tomorrow at 3pm",
                "parsed_date": datetime(2026, 4, 10, 14, 0, tzinfo=timezone.utc),
            }
        ]
        mock_llm.return_value = [
            ExtractedEvent(
                source_email_id="email_dry",
                from_email="someone@example.com",
                subject="Dry run test",
                title="Meeting Tomorrow",
                has_specific_time=True,
                start_time="2026-04-11T15:00:00+00:00",
                end_time="2026-04-11T16:00:00+00:00",
                description="Test",
            )
        ]

        original_file = dsc.MEETINGS_MEMORY_FILE
        dsc.MEETINGS_MEMORY_FILE = tmp_path / "meetings.md"
        try:
            with patch.object(dsc, "Memory") as MockMem:
                mock_mem_instance = MagicMock()
                mock_mem_instance.read_memory.return_value = (
                    "Memory not found: last-check-timestamp"
                )
                MockMem.return_value = mock_mem_instance

                import sys as _sys

                old_argv = _sys.argv
                _sys.argv = ["detect_schedule_conflicts.py", "--dry-run"]
                try:
                    ret = dsc.main()
                    assert ret == 0
                finally:
                    _sys.argv = old_argv

                # write_memory should NOT have been called
                mock_mem_instance.write_memory.assert_not_called()
        finally:
            dsc.MEETINGS_MEMORY_FILE = original_file

        mock_tg.assert_not_called()


# ===========================================================================
# Real API tests (skipped unless -m real_api)
# ===========================================================================


@pytest.mark.real_api
class TestRealApi:
    """Requires valid GOOGLE_* and TELEGRAM_* env vars."""

    def test_full_run_no_crash(self):
        """Verify the script completes without exception."""
        import sys as _sys

        old_argv = _sys.argv
        _sys.argv = ["detect_schedule_conflicts.py", "--days-back", "1"]
        try:
            import cron.detect_schedule_conflicts as dsc

            ret = dsc.main()
            assert ret in (0, 1)  # 1 is acceptable if Gmail auth fails in CI
        finally:
            _sys.argv = old_argv
