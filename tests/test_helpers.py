from __future__ import annotations

from datetime import datetime
import unittest
from zoneinfo import ZoneInfo

from calentrack.helpers import (
    CalendarEvent,
    current_month_window,
    current_week_window,
    estimate_completion_date,
    event_duration_in_window,
    filter_events_by_name,
    weekly_rate_from_window,
)


class HelpersTest(unittest.TestCase):
    def test_event_duration_is_clipped_to_window(self):
        tz = ZoneInfo("America/Buenos_Aires")
        event = CalendarEvent(
            title="Prepare exam",
            start=datetime(2026, 5, 18, 8, tzinfo=tz),
            end=datetime(2026, 5, 18, 12, tzinfo=tz),
        )
        start = datetime(2026, 5, 18, 10, tzinfo=tz)
        end = datetime(2026, 5, 18, 14, tzinfo=tz)

        self.assertEqual(event_duration_in_window(event, start, end), 2)

    def test_filter_events_by_name_is_case_insensitive(self):
        events = [
            CalendarEvent("Prepare Exam", datetime.min, datetime.min),
            CalendarEvent("Gym", datetime.min, datetime.min),
        ]

        filtered = filter_events_by_name(events, "exam")

        self.assertEqual([event.title for event in filtered], ["Prepare Exam"])

    def test_current_week_window(self):
        tz = ZoneInfo("America/Buenos_Aires")
        now = datetime(2026, 5, 22, 15, 30, tzinfo=tz)

        start, end = current_week_window("America/Buenos_Aires", now=now)

        self.assertEqual(start, datetime(2026, 5, 18, 0, 0, tzinfo=tz))
        self.assertEqual(end, now)

    def test_previous_month_window(self):
        tz = ZoneInfo("America/Buenos_Aires")
        now = datetime(2026, 5, 22, 15, 30, tzinfo=tz)

        start, end = current_month_window("America/Buenos_Aires", previous=True, now=now)

        self.assertEqual(start, datetime(2026, 4, 1, 0, 0, tzinfo=tz))
        self.assertEqual(end, datetime(2026, 5, 1, 0, 0, tzinfo=tz))

    def test_weekly_rate_from_partial_window(self):
        tz = ZoneInfo("America/Buenos_Aires")
        start = datetime(2026, 5, 18, 0, 0, tzinfo=tz)
        end = datetime(2026, 5, 21, 12, 0, tzinfo=tz)

        self.assertEqual(weekly_rate_from_window(14, start, end), 28)

    def test_estimate_completion_date(self):
        tz = ZoneInfo("America/Buenos_Aires")
        from_date = datetime(2026, 5, 22, tzinfo=tz)

        completion_date = estimate_completion_date(40, 10, 15, from_date)

        self.assertEqual(completion_date.date().isoformat(), "2026-06-05")


if __name__ == "__main__":
    unittest.main()
