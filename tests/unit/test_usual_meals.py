"""Recurring meals, the weekly scan's moment and the back-off window.

Expected values are worked out by hand. All data is synthetic.
"""

from datetime import UTC, date, datetime, time, timedelta
from uuid import uuid4

import pytest

from koach.domain.usual_meals import (
    LoggedMeal,
    explanation,
    foods_of,
    matching,
    recurring,
)
from koach.services.usual_meal_runs import _blocks, next_scan

OATS = ["Rolled oats", "milk", "Blueberries", "chia seeds"]
BOWL = ["Chicken breast", "white rice", "broccoli", "teriyaki sauce"]


def _meal(foods: list[str], day: int, at: time | None = None) -> LoggedMeal:
    return LoggedMeal(uuid4(), date(2026, 12, day), at, foods_of(foods))


def test_names_compare_without_case_punctuation_or_a_plain_plural():
    assert foods_of(["Blueberries", "blueberrie", "Chia-seeds"]) == {
        "blueberrie",
        "chia seed",
    }
    # A double s is not a plural.
    assert foods_of(["Swiss cheese", "Hummus"]) == {"swiss cheese", "hummu"}


def test_four_alike_meals_recur_and_three_do_not():
    three = [_meal(BOWL, d) for d in (1, 2, 3)]
    assert recurring(three) == []
    [found] = recurring([*three, _meal(BOWL, 4)])
    assert found.times == 4
    assert found.foods == ("broccoli", "chicken breast", "teriyaki sauce", "white rice")


def test_one_food_more_still_matches_but_half_the_foods_does_not():
    plain = [_meal(OATS, d) for d in (1, 2, 3)]
    # 4 shared of 5: 0.8, at least 0.75.
    with_banana = _meal([*OATS, "banana"], 4)
    # 2 shared of 6: a different meal.
    other = _meal(["rolled oats", "milk", "honey", "walnuts"], 5)
    [found] = recurring([*plain, with_banana, other])
    assert found.times == 4
    counted = matching([*plain, with_banana, other], found.foods)
    assert other.id not in {m.id for m in counted} and len(counted) == 4


def test_the_offer_copies_the_latest_meal_with_the_most_eaten_foods():
    latest_plain = _meal(OATS, 9)
    meals = [
        _meal(OATS, 2),
        latest_plain,
        # Later, but with an extra food: not the group's own foods.
        _meal([*OATS, "banana"], 12),
        _meal(OATS, 5),
    ]
    [found] = recurring(meals)
    assert found.meal_id == latest_plain.id


def test_time_of_day_never_splits_a_meal_and_words_the_explanation():
    morning = [_meal(OATS, d, time(7, 30)) for d in (1, 2, 3)]
    evening = _meal(OATS, 4, time(21, 0))
    [found] = recurring([*morning, evening])
    assert found.times == 4
    # 3 of 4 timed meals before 11:00 is at least two thirds.
    assert explanation([*morning, evening]) == (
        "Eaten 4 times in 6 weeks, usually before 11:00."
    )
    split = [*morning[:2], evening, _meal(OATS, 5, time(20, 0))]
    assert explanation(split) == "Eaten 4 times in 6 weeks."


def test_the_most_eaten_meal_comes_first():
    found = recurring(
        [_meal(BOWL, d) for d in range(1, 5)] + [_meal(OATS, d) for d in range(1, 7)]
    )
    assert [r.times for r in found] == [6, 4]


@pytest.mark.parametrize(
    ("now", "expected"),
    [
        # Mon 14 Dec 2026, 05:29 in New York (UTC−5): today's scan.
        (datetime(2026, 12, 14, 10, 29, tzinfo=UTC), datetime(2026, 12, 14, 10, 30)),
        # 05:30 exactly has had its scan: next Monday's.
        (datetime(2026, 12, 14, 10, 30, tzinfo=UTC), datetime(2026, 12, 21, 10, 30)),
        # Sunday night: the next morning.
        (datetime(2026, 12, 14, 4, 0, tzinfo=UTC), datetime(2026, 12, 14, 10, 30)),
        # Mon 9 Mar 2026 is past the clock change: 05:30 is 09:30 UTC.
        (datetime(2026, 3, 8, 12, 0, tzinfo=UTC), datetime(2026, 3, 9, 9, 30)),
    ],
)
def test_the_scan_is_monday_at_0530_in_the_persons_zone(now, expected):
    assert next_scan(now, "America/New_York") == expected.replace(tzinfo=UTC)


NOW = datetime(2026, 12, 14, 10, 30, tzinfo=UTC)


@pytest.mark.parametrize(
    ("status", "offer", "weeks_ago", "back_off", "blocks"),
    [
        ("waiting", None, None, 12, True),
        ("running", None, None, 12, True),
        ("done", "open", None, 12, True),
        ("done", "declined", 11, 12, True),
        ("done", "declined", 13, 12, False),
        ("done", "applied", 13, 12, False),
        # Never again.
        ("done", "declined", 200, None, True),
        # Refused, dropped or skipped: offered again at the next scan.
        ("done", "refused", 1, 12, False),
        ("failed", "dropped", None, 12, False),
        ("skipped", None, None, None, False),
    ],
)
def test_an_earlier_offer_holds_its_foods_back_for_the_back_off_window(
    status, offer, weeks_ago, back_off, blocks
):
    decided = None if weeks_ago is None else NOW - timedelta(weeks=weeks_ago)
    assert _blocks(status, offer, decided, back_off, NOW) is blocks
