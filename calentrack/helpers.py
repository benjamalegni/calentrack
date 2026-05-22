from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
import os
from pathlib import Path
from typing import Iterable
from urllib.parse import quote
from zoneinfo import ZoneInfo


DEFAULT_TIMEZONE = "America/Buenos_Aires"


@dataclass(frozen=True)
class CalendarEvent:
    title: str
    start: datetime
    end: datetime
    calendar_name: str = ""

    @property
    def duration_hours(self) -> float:
        return max((self.end - self.start).total_seconds(), 0) / 3600


def load_env_file(path: str | os.PathLike[str] = ".env") -> list[str]:
    """Load simple KEY=VALUE pairs without overriding existing environment values."""
    env_path = Path(path)
    if not env_path.exists():
        return []

    loaded: list[str] = []
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        if "=" not in line:
            continue

        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip("'").strip('"')
        if key and key not in os.environ:
            os.environ[key] = value
            loaded.append(key)

    return loaded


def connect_to_icloud_calendar():
    """Connect to iCloud calendar via CalDAV and return available calendars."""
    try:
        import caldav
    except ImportError as exc:
        raise RuntimeError(
            "Missing dependency 'caldav'. Install the project environment with "
            "`conda env create -f environment.yml` or `pip install -r requirements.txt`."
        ) from exc

    username = os.getenv("ICLOUD_USERNAME")
    password = os.getenv("ICLOUD_APP_PASSWORD")

    if not username or not password:
        raise ValueError(
            "Missing iCloud credentials. Set ICLOUD_USERNAME and "
            "ICLOUD_APP_PASSWORD environment variables."
        )

    url = f"https://{quote(username)}:{quote(password)}@caldav.icloud.com"
    client = caldav.DAVClient(url)
    principal = client.principal()
    calendars = principal.calendars()

    if not calendars:
        raise RuntimeError("No calendars found for the configured iCloud account.")

    return calendars


def calendar_display_name(calendar) -> str:
    name = getattr(calendar, "name", None)
    if callable(name):
        try:
            name = name()
        except Exception:
            name = None
    if name:
        return str(name)

    url = getattr(calendar, "url", None)
    if url:
        return str(url).rstrip("/").split("/")[-1]

    return "Unknown calendar"


def parse_date(value: str | date | datetime) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(value)


def coerce_datetime(
    value: str | date | datetime,
    timezone_name: str = DEFAULT_TIMEZONE,
    *,
    end_of_day: bool = False,
) -> datetime:
    tz = ZoneInfo(timezone_name)

    if isinstance(value, datetime):
        dt = value
    else:
        parsed_date = parse_date(value)
        dt = datetime.combine(parsed_date, time.max if end_of_day else time.min)

    if dt.tzinfo is None:
        return dt.replace(tzinfo=tz)
    return dt.astimezone(tz)


def current_week_window(
    timezone_name: str = DEFAULT_TIMEZONE,
    *,
    previous: bool = False,
    now: datetime | None = None,
) -> tuple[datetime, datetime]:
    tz = ZoneInfo(timezone_name)
    current = now.astimezone(tz) if now else datetime.now(tz)
    week_start = datetime.combine(
        current.date() - timedelta(days=current.weekday()),
        time.min,
        tzinfo=tz,
    )

    if previous:
        start = week_start - timedelta(days=7)
        end = week_start
    else:
        start = week_start
        end = current

    return start, end


def current_month_window(
    timezone_name: str = DEFAULT_TIMEZONE,
    *,
    previous: bool = False,
    now: datetime | None = None,
) -> tuple[datetime, datetime]:
    tz = ZoneInfo(timezone_name)
    current = now.astimezone(tz) if now else datetime.now(tz)
    month_start = datetime.combine(
        current.date().replace(day=1),
        time.min,
        tzinfo=tz,
    )

    if not previous:
        return month_start, current

    previous_month_last_day = month_start.date() - timedelta(days=1)
    previous_month_start = previous_month_last_day.replace(day=1)
    return (
        datetime.combine(previous_month_start, time.min, tzinfo=tz),
        month_start,
    )


def event_overlaps_window(event: CalendarEvent, start: datetime, end: datetime) -> bool:
    return event.start < end and event.end > start


def event_duration_in_window(
    event: CalendarEvent,
    start: datetime,
    end: datetime,
) -> float:
    overlap_start = max(event.start, start)
    overlap_end = min(event.end, end)
    return max((overlap_end - overlap_start).total_seconds(), 0) / 3600


def filter_events_by_name(
    events: Iterable[CalendarEvent],
    event_name: str | None,
) -> list[CalendarEvent]:
    if not event_name:
        return list(events)

    needle = event_name.casefold()
    return [event for event in events if needle in event.title.casefold()]


def extract_event(raw_event, calendar_name: str, timezone_name: str) -> CalendarEvent | None:
    vevent = getattr(getattr(raw_event, "vobject_instance", None), "vevent", None)
    if vevent is None:
        return None

    title = str(getattr(getattr(vevent, "summary", None), "value", "Untitled event"))
    start_value = getattr(getattr(vevent, "dtstart", None), "value", None)
    if start_value is None:
        return None

    end_property = getattr(vevent, "dtend", None)
    duration_property = getattr(vevent, "duration", None)
    start = coerce_datetime(start_value, timezone_name)

    if end_property is not None:
        end = coerce_datetime(end_property.value, timezone_name)
    elif duration_property is not None:
        end = start + duration_property.value
    else:
        end = start

    return CalendarEvent(
        title=title,
        start=start,
        end=end,
        calendar_name=calendar_name,
    )


def fetch_events(
    calendars,
    start: datetime,
    end: datetime,
    timezone_name: str = DEFAULT_TIMEZONE,
    calendar_names: Iterable[str] | None = None,
) -> list[CalendarEvent]:
    selected_calendars = {
        calendar_name.casefold() for calendar_name in calendar_names or [] if calendar_name
    }
    events: list[CalendarEvent] = []

    for calendar in calendars:
        calendar_name = calendar_display_name(calendar)
        if selected_calendars and calendar_name.casefold() not in selected_calendars:
            continue

        raw_events = calendar.search(start=start, end=end, event=True, expand=True)
        for raw_event in raw_events:
            event = extract_event(raw_event, calendar_name, timezone_name)
            if event and event_overlaps_window(event, start, end):
                events.append(event)

    return sorted(events, key=lambda event: (event.start, event.title))


def get_work_week_events(
    calendars,
    event_name: str | None,
    start_date: str | date | datetime,
    end_date: str | date | datetime,
    timezone_name: str = DEFAULT_TIMEZONE,
) -> tuple[list[CalendarEvent], float]:
    start = coerce_datetime(start_date, timezone_name)
    end = coerce_datetime(end_date, timezone_name, end_of_day=True)
    events = filter_events_by_name(fetch_events(calendars, start, end, timezone_name), event_name)
    total_duration = sum(event_duration_in_window(event, start, end) for event in events)
    return events, total_duration


def summarize_by_title(
    events: Iterable[CalendarEvent],
    start: datetime,
    end: datetime,
) -> list[tuple[str, float]]:
    totals: dict[str, float] = defaultdict(float)
    for event in events:
        totals[event.title] += event_duration_in_window(event, start, end)
    return sorted(totals.items(), key=lambda item: (-item[1], item[0].casefold()))


def summarize_by_calendar(
    events: Iterable[CalendarEvent],
    start: datetime,
    end: datetime,
) -> list[tuple[str, float]]:
    totals: dict[str, float] = defaultdict(float)
    for event in events:
        totals[event.calendar_name or "Unknown calendar"] += event_duration_in_window(
            event,
            start,
            end,
        )
    return sorted(totals.items(), key=lambda item: (-item[1], item[0].casefold()))


def weekly_rate_from_window(total_hours: float, start: datetime, end: datetime) -> float:
    days = max((end - start).total_seconds() / 86400, 0)
    if days == 0:
        return 0
    return total_hours / days * 7


def estimate_completion_date(
    target_hours: float,
    completed_hours: float,
    weekly_rate_hours: float,
    from_date: datetime,
) -> datetime | None:
    remaining_hours = max(target_hours - completed_hours, 0)
    if remaining_hours == 0:
        return from_date
    if weekly_rate_hours <= 0:
        return None
    return from_date + timedelta(days=(remaining_hours / weekly_rate_hours) * 7)
