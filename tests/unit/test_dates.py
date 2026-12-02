"""Local dates and weeks in the profile's time zone (constitution 6.1, NFR-5)."""

from datetime import UTC, date, datetime

import pytest

from koach.domain.dates import local_date, now_line, stamp, time_zones, week_of


def test_late_sunday_evening_in_new_york_is_still_that_sunday():
    # 23:30 EST on Sun 29 Nov 2026 is 04:30 UTC on Monday 30 Nov.
    instant = datetime(2026, 11, 30, 4, 30, tzinfo=UTC)
    day = local_date(instant, "America/New_York")
    assert day == date(2026, 11, 29)
    assert day.strftime("%A") == "Sunday"
    assert week_of(day) == (date(2026, 11, 23), date(2026, 11, 29))
    # The same instant in London is already Monday, the first day of the next week.
    london = local_date(instant, "Europe/London")
    assert london == date(2026, 11, 30)
    assert week_of(london) == (date(2026, 11, 30), date(2026, 12, 6))


@pytest.mark.parametrize(
    ("day", "monday"),
    [
        (date(2026, 11, 23), date(2026, 11, 23)),  # a Monday is its own start
        (date(2026, 11, 29), date(2026, 11, 23)),  # Sunday ends the week
        (date(2027, 1, 1), date(2026, 12, 28)),  # across the new year
    ],
)
def test_a_week_runs_monday_to_sunday(day, monday):
    start, end = week_of(day)
    assert start == monday
    assert (end - start).days == 6
    assert start.weekday() == 0 and end.weekday() == 6


def test_a_naive_instant_is_refused():
    with pytest.raises(ValueError):
        local_date(datetime(2026, 11, 29, 23, 30), "America/New_York")


def test_only_zones_zoneinfo_knows_are_time_zones():
    assert "America/New_York" in time_zones()
    assert "Mars/Olympus_Mons" not in time_zones()
    assert "" not in time_zones()


def test_the_agent_reads_now_with_its_weekday_time_and_week_in_the_zone():
    # 02:14 UTC on Thu 3 Dec is still Wednesday evening in New York (T82).
    instant = datetime(2026, 12, 3, 2, 14, tzinfo=UTC)
    assert now_line(instant, "America/New_York") == (
        "Today is Wednesday 2 December 2026, 9:14 pm (2026-12-02), in "
        "America/New_York. This week is Mon 30 Nov – Sun 6 Dec "
        "(2026-11-30 to 2026-12-06)."
    )
    # Noon and midnight read as 12, not 0.
    assert stamp(datetime(2026, 12, 7, 0, 5, tzinfo=UTC), "UTC") == (
        "Monday 7 December 2026, 12:05 am"
    )
    assert stamp(datetime(2026, 12, 7, 12, 0, tzinfo=UTC), "UTC").endswith("12:00 pm")
