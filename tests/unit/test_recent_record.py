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


class _Walked(list):
    """A list that counts the items every walk over it visits."""

    visits = 0

    def __iter__(self):
        for item in super().__iter__():
            self.visits += 1
            yield item


def test_a_year_of_periods_reads_the_log_in_time_that_grows_with_the_log():
    # A streak reads up to 366 days from one log of a year of meals (T87).
    # Each day has 0, 1 or 2 meals of 5 g fibre, by the day's ordinal.
    fibre = HabitRule("day", "amount", "nutrient", nutrient="fibre_g")
    days = [date.fromordinal(WED.toordinal() - n) for n in range(366)]
    meals = _Walked(
        MealFact(day, totals={"fibre_g": Decimal(5)})
        for day in days
        for _ in range(day.toordinal() % 3)
    )
    record = recent_record(
        fibre, WED, started_on=days[-1], ended_on=None,
        target_on=lambda _: Target(Decimal(10), "at_least"), answer_for=lambda _: None,
        log=Log(meals=meals), today=WED, count=366,
    )  # fmt: skip
    # 25 Nov 2026 is ordinal 739945: 1 meal, 5 g; the 24th none; the 23rd 2
    # meals, 10 g.
    assert [p.reading and p.reading.value for p in record[-3:]] == [
        Decimal(10),
        None,
        Decimal(5),
    ]
    assert [p.mark for p in record[-3:]] == ["reached", "not_recorded", "recorded"]
    # Reading period by period from the whole log would walk it 366 times.
    assert meals.visits <= 2 * len(meals)


def test_a_removed_habit_has_no_mark_from_the_day_it_ended():
    rule = HabitRule("day", "check_in")
    # Removed on Tuesday: shows through Monday (D2).
    assert _marks(rule, ended=date(2026, 11, 24))[-3:] == ["not_recorded", None, None]
