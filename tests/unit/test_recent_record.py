"""A habit's recent record: the SEA-11 rules (TDD 5.2).

Read on Wed 25 Nov 2026. A day habit's record is Thu 19 to Wed 25 Nov; a week
habit's the weeks of 2, 9, 16 and 23 Nov.
"""

from datetime import date
from decimal import Decimal

from koach.domain.habit_progress import DayTotalFact, HabitRule, Log, MealFact
from koach.domain.recent_record import recent_record
from koach.domain.seasons import Target

WED = date(2026, 11, 25)


def _marks(rule, log=None, started=date(2026, 11, 1), ended=None, target=None,
           answers=None, on=WED):  # fmt: skip
    answers = answers or {}
    log = log or Log()
    return [
        p.mark
        for p in recent_record(
            rule,
            on,
            started_on=started,
            ended_on=ended,
            target_on=lambda _: target,
            answer_for=answers.get,
            log=log,
            today=WED,
        )
    ]


def test_a_day_habit_shows_seven_days_ending_today_from_what_is_recorded_so_far():
    steps = HabitRule("day", "amount", "measurement", measurement_kind="steps")
    log = Log(
        day_totals=[
            DayTotalFact(date(2026, 11, 19), "steps", Decimal(9000)),
            DayTotalFact(date(2026, 11, 20), "steps", Decimal(3000)),
            # Today so far: short of the target, recorded but not reached.
            DayTotalFact(WED, "steps", Decimal(4100)),
        ]
    )
    marks = _marks(steps, log, target=Target(Decimal(8000), "at_least"))
    assert marks == [
        "reached", "recorded", "not_recorded", "not_recorded",
        "not_recorded", "not_recorded", "recorded",
    ]  # fmt: skip


def test_a_check_in_answered_no_is_recorded_but_not_reached():
    rule = HabitRule("day", "check_in")
    answers = {date(2026, 11, 23): True, date(2026, 11, 24): False}
    assert _marks(rule, answers=answers)[-3:] == ["reached", "recorded", "not_recorded"]


def test_an_at_most_count_with_nothing_recorded_is_reached_once_its_period_is_over():
    meals = HabitRule("week", "count", "meals")
    log = Log(meals=[MealFact(date(2026, 11, 10)), MealFact(date(2026, 11, 11))])
    marks = _marks(meals, log, target=Target(Decimal(1), "at_most"))
    # 2 Nov: none, over → reached; 9 Nov: 2 meals, over the limit; 16 Nov:
    # none → reached; this week: nothing yet, so the not-recorded dot.
    assert marks == ["reached", "recorded", "reached", "not_recorded"]


def test_a_count_with_no_entries_is_not_recorded_even_after_its_period():
    # 0 / 3 rides: no entry recorded, so the small dot, never a miss (UI-12).
    rides = HabitRule("week", "count", "training", activity_type="ride")
    marks = _marks(rides, target=Target(Decimal(3), "at_least"))
    assert marks == ["not_recorded"] * 4


def test_periods_before_the_habit_started_have_no_mark():
    rule = HabitRule("day", "check_in")
    assert _marks(rule, started=date(2026, 11, 23)) == [
        None, None, None, None, "not_recorded", "not_recorded", "not_recorded",
    ]  # fmt: skip
    week = HabitRule("week", "check_in")
    # A week habit added on Wednesday shows from this week (D2).
    assert _marks(week, started=WED) == [None, None, None, "not_recorded"]


def test_a_removed_habit_has_no_mark_from_the_day_it_ended():
    rule = HabitRule("day", "check_in")
    # Removed on Tuesday: shows through Monday (D2).
    assert _marks(rule, ended=date(2026, 11, 24))[-3:] == ["not_recorded", None, None]
