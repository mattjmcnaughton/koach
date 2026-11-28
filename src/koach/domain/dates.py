"""Local dates, today and weeks in the profile's time zone (constitution 6.1, U10).

Entries and plan items carry a local date that is stored, never derived from a
timestamp, so changing the time zone moves no entry. What the zone decides is
"today" and so which period is current. A week runs Monday to Sunday (NFR-5).
System timestamps are UTC.
"""

from datetime import date, datetime, timedelta
from functools import cache
from zoneinfo import ZoneInfo, available_timezones


@cache
def time_zones() -> frozenset[str]:
    """The IANA zones `zoneinfo` knows; any other is refused (TDD 5.1)."""
    return frozenset(available_timezones())


def local_date(instant: datetime, time_zone: str) -> date:
    """The calendar date of an aware `instant` in `time_zone`."""
    if instant.tzinfo is None:
        raise ValueError("instant must be timezone-aware")
    return instant.astimezone(ZoneInfo(time_zone)).date()


def week_of(day: date) -> tuple[date, date]:
    """The Monday and Sunday of the week holding `day`."""
    monday = day - timedelta(days=day.weekday())
    return monday, monday + timedelta(days=6)
