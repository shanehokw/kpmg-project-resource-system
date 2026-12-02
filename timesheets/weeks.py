"""Week arithmetic (CONTEXT.md, Week): seven days starting on Monday."""

import datetime

from django.utils import timezone

DAYS_PER_WEEK = 7
MONDAY = 0


def get_week_start(day: datetime.date) -> datetime.date:
    """Return the Monday of the week that contains `day`."""
    return day - datetime.timedelta(days=day.weekday())


def get_current_week_start() -> datetime.date:
    """Return this week's Monday, using today in the configured time zone."""
    return get_week_start(timezone.localdate())


def is_week_start(day: datetime.date) -> bool:
    return day.weekday() == MONDAY


def list_week_days(week_start: datetime.date) -> list[datetime.date]:
    """Return the seven dates of the week starting on `week_start`."""
    return [
        week_start + datetime.timedelta(days=offset) for offset in range(DAYS_PER_WEEK)
    ]
