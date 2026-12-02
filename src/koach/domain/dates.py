"""Local dates, today and weeks in the profile's time zone (constitution 6.1, U10).

Entries and plan items carry a local date that is stored, never derived from a
timestamp, so changing the time zone moves no entry. What the zone decides is
"today" and so which period is current. A week runs Monday to Sunday (NFR-5).
System timestamps are UTC.
"""

import re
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


def _clock(local: datetime) -> str:
    half = "am" if local.hour < 12 else "pm"
    return f"{local.hour % 12 or 12}:{local.minute:02d} {half}"


def stamp(instant: datetime, time_zone: str) -> str:
    """`instant` as the person reads it, such as "Monday 30 November 2026, 7:02 am"."""
    local = instant.astimezone(ZoneInfo(time_zone))
    return f"{local:%A} {local.day} {local:%B %Y}, {_clock(local)}"


# What a person's message to the model starts with: when it was sent (T82).
SENT_LINE = re.compile(r"\A\[Sent [^\]\n]*\]\n?")


def sent_line(instant: datetime, time_zone: str) -> str:
    """The line before a person's words in the model's history (T82)."""
    return f"[Sent {stamp(instant, time_zone)}]"


def now_line(now: datetime, time_zone: str) -> str:
    """The agent's sense of now: the weekday, date, time and this week (T82)."""
    today = now.astimezone(ZoneInfo(time_zone)).date()
    monday, sunday = week_of(today)
    return (
        f"Today is {stamp(now, time_zone)} ({today.isoformat()}), in {time_zone}. "
        f"This week is Mon {monday.day} {monday:%b} – Sun {sunday.day} {sunday:%b} "
        f"({monday.isoformat()} to {sunday.isoformat()})."
    )
