"""The four visibility cases in TDD 5.2, worked by hand around Wed 25 Nov 2026."""

from datetime import date

import pytest

from koach.domain.seasons import period_of, shows_in

MON, TUE, WED, SUN = (
    date(2026, 11, 23),
    date(2026, 11, 24),
    date(2026, 11, 25),
    date(2026, 11, 29),
)
LAST_SUN = date(2026, 11, 22)
STARTED = date(2026, 11, 2)


@pytest.mark.parametrize(
    ("period", "day", "started_on", "ended_on", "shows"),
    [
        # A day habit removed on Wednesday shows through Tuesday.
        ("day", TUE, STARTED, WED, True),
        ("day", WED, STARTED, WED, False),
        # A week habit removed on Wednesday shows through last week.
        ("week", LAST_SUN, STARTED, WED, True),
        ("week", MON, STARTED, WED, False),
        # Added and removed the same day: shows nowhere.
        ("day", WED, WED, WED, False),
        ("week", WED, WED, WED, False),
        # A week habit added on Wednesday shows from this week, Monday included.
        ("week", MON, WED, None, True),
        ("week", LAST_SUN, WED, None, False),
        ("day", TUE, WED, None, False),
    ],
)
def test_when_a_habit_shows(period, day, started_on, ended_on, shows):
    assert shows_in(period, day, started_on, ended_on) is shows


def test_a_week_runs_monday_to_sunday():
    assert period_of("week", WED) == (MON, SUN)
    assert period_of("day", WED) == (WED, WED)
