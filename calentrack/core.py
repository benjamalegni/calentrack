from __future__ import annotations

import argparse
from datetime import datetime
import os
import sys
from zoneinfo import ZoneInfo

from calentrack.helpers import (
    DEFAULT_TIMEZONE,
    calendar_display_name,
    coerce_datetime,
    connect_to_icloud_calendar,
    current_month_window,
    current_week_window,
    estimate_completion_date,
    event_duration_in_window,
    fetch_events,
    filter_events_by_name,
    load_env_file,
    summarize_by_calendar,
    summarize_by_title,
    weekly_rate_from_window,
)


def _optional_float(value: str | None) -> float | None:
    if value in (None, ""):
        return None
    return float(value)


def _calendar_names_from_env() -> list[str]:
    value = os.getenv("CALENDAR_NAMES", "")
    return [item.strip() for item in value.split(",") if item.strip()]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Track iCloud Calendar time by event name and reporting period.",
    )
    parser.add_argument("--start", help="Start date, YYYY-MM-DD.")
    parser.add_argument("--end", help="End date, YYYY-MM-DD. Included through end of day.")
    parser.add_argument(
        "--period",
        choices=("week", "month"),
        default=os.getenv("PERIOD", "week"),
        help="Reporting period used when --start is not provided.",
    )
    parser.add_argument(
        "--previous-period",
        action="store_true",
        default=os.getenv("PREVIOUS_PERIOD", "").lower() in {"1", "true", "yes"},
        help="Report the previous full week or month.",
    )
    parser.add_argument(
        "--event",
        default=os.getenv("EVENT_NAME"),
        help="Case-insensitive substring used to filter events.",
    )
    parser.add_argument(
        "--calendar",
        action="append",
        default=[],
        help="Calendar name to include. Can be passed multiple times.",
    )
    parser.add_argument(
        "--timezone",
        default=os.getenv("TIMEZONE", DEFAULT_TIMEZONE),
        help=f"Timezone for report windows. Default: {DEFAULT_TIMEZONE}.",
    )
    parser.add_argument(
        "--weekly-goal-hours",
        type=float,
        default=_optional_float(os.getenv("WEEKLY_GOAL_HOURS")),
    )
    parser.add_argument(
        "--monthly-goal-hours",
        type=float,
        default=_optional_float(os.getenv("MONTHLY_GOAL_HOURS")),
    )
    parser.add_argument(
        "--target-total-hours",
        type=float,
        default=_optional_float(os.getenv("TARGET_TOTAL_HOURS")),
        help="Total hours needed for a goal, used for completion date projection.",
    )
    parser.add_argument(
        "--completed-hours",
        type=float,
        default=_optional_float(os.getenv("COMPLETED_HOURS")),
        help="Already completed hours for the target. Defaults to this report total.",
    )
    parser.add_argument(
        "--list-calendars",
        action="store_true",
        help="Print available calendar names and exit.",
    )
    return parser


def resolve_window(args: argparse.Namespace) -> tuple[datetime, datetime]:
    tz = ZoneInfo(args.timezone)

    if args.start:
        start = coerce_datetime(args.start, args.timezone)
        if args.end:
            end = coerce_datetime(args.end, args.timezone, end_of_day=True)
        else:
            end = datetime.now(tz)
        return start, end

    if args.period == "month":
        return current_month_window(args.timezone, previous=args.previous_period)
    return current_week_window(args.timezone, previous=args.previous_period)


def format_hours(hours: float) -> str:
    return f"{hours:.2f} h"


def print_goal_progress(label: str, total_hours: float, goal_hours: float | None) -> None:
    if goal_hours is None:
        return

    percentage = (total_hours / goal_hours * 100) if goal_hours > 0 else 0
    remaining = max(goal_hours - total_hours, 0)
    print(f"{label}: {format_hours(total_hours)} / {format_hours(goal_hours)} ({percentage:.1f}%)")
    print(f"Restante: {format_hours(remaining)}")


def print_report(args: argparse.Namespace) -> None:
    calendars = connect_to_icloud_calendar()

    if args.list_calendars:
        print("Calendars:")
        for calendar in calendars:
            print(f"- {calendar_display_name(calendar)}")
        return

    start, end = resolve_window(args)
    calendar_names = args.calendar or _calendar_names_from_env()

    events = fetch_events(
        calendars,
        start,
        end,
        timezone_name=args.timezone,
        calendar_names=calendar_names,
    )
    events = filter_events_by_name(events, args.event)
    total_hours = sum(event_duration_in_window(event, start, end) for event in events)
    weekly_rate = weekly_rate_from_window(total_hours, start, end)

    print("=== Calentrack Report ===")
    print(f"Window: {start:%Y-%m-%d %H:%M} -> {end:%Y-%m-%d %H:%M} ({args.timezone})")
    if args.event:
        print(f"Event filter: {args.event}")
    if calendar_names:
        print(f"Calendars: {', '.join(calendar_names)}")
    print(f"Events: {len(events)}")
    print(f"Total time: {format_hours(total_hours)}")
    print(f"Weekly rate: {format_hours(weekly_rate)}")

    if args.period == "week" or args.weekly_goal_hours is not None:
        print_goal_progress("Weekly goal", total_hours, args.weekly_goal_hours)
    if args.period == "month" or args.monthly_goal_hours is not None:
        print_goal_progress("Monthly goal", total_hours, args.monthly_goal_hours)

    if args.target_total_hours is not None:
        completed_hours = args.completed_hours if args.completed_hours is not None else total_hours
        completion_date = estimate_completion_date(
            args.target_total_hours,
            completed_hours,
            weekly_rate,
            end,
        )
        print(f"Target total: {format_hours(args.target_total_hours)}")
        print(f"Completed for projection: {format_hours(completed_hours)}")
        if completion_date:
            print(f"Estimated completion date: {completion_date:%Y-%m-%d}")
        else:
            print("Estimated completion date: unavailable with a zero weekly rate")

    print("")
    print("By calendar:")
    for calendar_name, hours in summarize_by_calendar(events, start, end):
        print(f"- {calendar_name}: {format_hours(hours)}")

    print("")
    print("By event:")
    for title, hours in summarize_by_title(events, start, end):
        print(f"- {title}: {format_hours(hours)}")

    print("")
    print("Events:")
    for event in events:
        clipped_hours = event_duration_in_window(event, start, end)
        print(
            f"- {event.start:%Y-%m-%d %H:%M} | {event.title} | "
            f"{format_hours(clipped_hours)} | {event.calendar_name}"
        )


def main(argv: list[str] | None = None) -> int:
    load_env_file()
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        print_report(args)
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
