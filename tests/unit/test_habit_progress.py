"""Habit progress: every worked example in TDD 7.1, with the reading and colour.

Expected values are worked out by hand from the table, not from the code.
Day examples are read on Wed 25 Nov 2026, still in progress; the weekly steps
example on Sun 29 Nov, the last day of the week of Mon 23 Nov.
"""

from datetime import date
from decimal import Decimal

import pytest

from koach.domain.habit_progress import (
    DayTotalFact,
    DrinkFact,
    HabitRule,
    Log,
    MealFact,
    PortionFact,
    TrainingFact,
    habit_progress,
)
from koach.domain.seasons import Target

WED = date(2026, 11, 25)
MON, SUN = date(2026, 11, 23), date(2026, 11, 29)

STEPS_DAY = HabitRule("day", "amount", "measurement", measurement_kind="steps")
STEPS_WEEK = HabitRule("week", "amount", "measurement", measurement_kind="steps")
RIDES = HabitRule("week", "count", "training", activity_type="ride")
TRAINING = HabitRule("week", "count", "training")
VEG = HabitRule("day", "amount", "food_label", food_label="vegetable")
UPF = HabitRule("day", "amount", "food_label", food_label="ultra_processed")
CALORIES = HabitRule("day", "amount", "nutrient", nutrient="calories")

AT_LEAST_8000 = Target(Decimal(8000), "at_least")
AT_LEAST_3 = Target(Decimal(3), "at_least")
AT_LEAST_4 = Target(Decimal(4), "at_least")
AT_MOST_1 = Target(Decimal(1), "at_most")
ABOUT_2200 = Target(Decimal(2200), "about", Decimal(150))
AT_LEAST_56000 = Target(Decimal(56000), "at_least")


def _portion(*labels: str, calories: str | None = None, est: bool = False):
    return PortionFact(
        labels=labels,
        nutrients={"calories": None if calories is None else Decimal(calories)},
        estimated=("calories",) if est else (),
    )


def _meal(*portions: PortionFact, calories: str | None = None, est: bool = False):
    return MealFact(
        WED,
        portions=portions,
        totals={"calories": None if calories is None else Decimal(calories)},
        estimated=("calories",) if est else (),
    )


def _steps(day: date, value: int) -> DayTotalFact:
    return DayTotalFact(day, "steps", Decimal(value))


# (habit, target, log, today, value, state, estimated, incomplete)
EXAMPLES = {
    "steps 4,100 / 8,000, in progress": (
        STEPS_DAY, AT_LEAST_8000, Log(day_totals=[_steps(WED, 4100)]),
        WED, "4100", "in_progress", False, False,
    ),
    "steps nothing: —, not recorded": (
        STEPS_DAY, AT_LEAST_8000, Log(), WED, None, "not_recorded", False, False,
    ),
    "rides 2 / 3": (
        RIDES, AT_LEAST_3,
        Log(training=[TrainingFact(MON, "ride"), TrainingFact(WED, "ride"),
                      TrainingFact(WED, "strength")]),
        WED, "2", "in_progress", False, False,
    ),
    "rides 0 / 3 with no training": (
        RIDES, AT_LEAST_3, Log(), WED, "0", "in_progress", False, False,
    ),
    "training 4 / 4, reached": (
        TRAINING, AT_LEAST_4,
        Log(training=[TrainingFact(MON, "ride"), TrainingFact(MON, "ride"),
                      TrainingFact(WED, "run"), TrainingFact(WED, "strength")]),
        WED, "4", "reached", False, False,
    ),
    "vegetables 0 portions": (
        VEG, None, Log(meals=[_meal(_portion("fruit"), _portion())]),
        WED, "0", "recorded", False, False,
    ),
    "vegetables 2+ portions, incomplete": (
        VEG, None,
        Log(meals=[_meal(_portion("vegetable"), _portion("vegetable", "legume")),
                   _meal(calories="800")]),
        WED, "2", "recorded", False, True,
    ),
    "ultra-processed 1+ / ≤1, in progress, not at the limit": (
        UPF, AT_MOST_1,
        Log(meals=[_meal(_portion("ultra_processed"), _portion()), _meal()]),
        WED, "1", "in_progress", False, True,
    ),
    "ultra-processed 2+ / ≤1, over": (
        UPF, AT_MOST_1,
        Log(meals=[_meal(_portion("ultra_processed"), _portion("ultra_processed")),
                   _meal()]),
        WED, "2", "over", False, True,
    ),
    "calories ≈ 1,450 / ~2,200, in progress": (
        CALORIES, ABOUT_2200,
        Log(meals=[_meal(calories="650", est=True), _meal(calories="800")]),
        WED, "1450", "in_progress", True, False,
    ),
    "calories 2,100+ / ~2,200, in progress, not on target": (
        CALORIES, ABOUT_2200,
        Log(meals=[_meal(calories="1300"), _meal(calories="800")],
            drinks=[DrinkFact(WED)]),
        WED, "2100", "in_progress", False, True,
    ),
    "calories 2,400+ / ~2,200, over": (
        CALORIES, ABOUT_2200,
        Log(meals=[_meal(calories="1600"), _meal(calories="800")],
            drinks=[DrinkFact(WED)]),
        WED, "2400", "over", False, True,
    ),
    "weekly steps 60,000+ / 56,000, reached": (
        STEPS_WEEK, AT_LEAST_56000,
        Log(day_totals=[_steps(date(2026, 11, d), 12000)
                        for d in (23, 24, 26, 27, 29)]),
        SUN, "60000", "reached", False, True,
    ),
}  # fmt: skip


@pytest.mark.parametrize("name", list(EXAMPLES))
def test_worked_examples(name):
    rule, target, log, today, value, state, estimated, incomplete = EXAMPLES[name]
    first, last = (MON, SUN) if rule.period == "week" else (today, today)
    reading = habit_progress(
        rule, first, last, target=target, answer=None, log=log, today=today
    )
    assert reading.state == state
    assert reading.value == (None if value is None else Decimal(value))
    assert reading.estimated is estimated
    assert reading.incomplete is incomplete


def test_the_gaps_are_named():
    # "2 portions, 1 meal without portions"; "2 days without steps".
    _, _, log, today, *_ = EXAMPLES["vegetables 2+ portions, incomplete"]
    veg = habit_progress(
        VEG, today, today, target=None, answer=None, log=log, today=today
    )
    assert veg.gaps == {"meal": 1}
    _, _, log, today, *_ = EXAMPLES["weekly steps 60,000+ / 56,000, reached"]
    steps = habit_progress(
        STEPS_WEEK, MON, SUN, target=AT_LEAST_56000, answer=None, log=log, today=today
    )
    assert steps.gaps == {"day": 2}


def test_a_week_of_steps_counts_only_the_days_so_far_as_gaps():
    log = Log(day_totals=[_steps(MON, 9000)])
    # On Wednesday, Tuesday and Wednesday lack steps; Thursday on are not yet.
    reading = habit_progress(
        STEPS_WEEK, MON, SUN, target=AT_LEAST_56000, answer=None, log=log, today=WED
    )
    assert (reading.value, reading.gaps, reading.state) == (
        Decimal(9000), {"day": 2}, "in_progress",
    )  # fmt: skip


def test_an_incomplete_amount_short_of_at_least_stays_in_progress_after_the_period():
    log = Log(meals=[_meal(calories="1000"), _meal()])
    target = Target(Decimal(2000), "at_least")
    reading = habit_progress(
        CALORIES, WED, WED, target=target, answer=None, log=log, today=SUN
    )
    # The gap could hold the rest, so it is never read as not reached.
    assert reading.state == "in_progress"


def test_an_at_most_count_with_no_entries_is_on_target_only_once_the_period_ends():
    limit = Target(Decimal(1), "at_most")
    meals = HabitRule("day", "count", "meals")
    during = habit_progress(
        meals, WED, WED, target=limit, answer=None, log=Log(), today=WED
    )
    after = habit_progress(
        meals, WED, WED, target=limit, answer=None, log=Log(), today=SUN
    )
    assert (during.state, after.state) == ("in_progress", "on_target")


def test_a_check_in_reads_its_answer_or_not_answered():
    rule = HabitRule("day", "check_in")

    def read(answer):
        return habit_progress(
            rule, WED, WED, target=None, answer=answer, log=Log(), today=WED
        ).state

    assert (read(None), read(True), read(False)) == (
        "not_recorded", "reached", "not_reached",
    )  # fmt: skip


def test_a_training_session_of_unknown_type_leaves_a_typed_count_unknown():
    log = Log(training=[TrainingFact(WED, "ride"), TrainingFact(WED, None)])
    typed = habit_progress(
        RIDES, MON, SUN, target=AT_LEAST_3, answer=None, log=log, today=WED
    )
    anything = habit_progress(
        TRAINING, MON, SUN, target=None, answer=None, log=log, today=WED
    )
    assert (typed.state, typed.value) == ("not_recorded", None)
    assert anything.value == Decimal(2)


@pytest.mark.parametrize(
    ("rule", "target", "log", "today", "state"),
    [
        # About: a complete total inside the band is on target.
        (CALORIES, ABOUT_2200, Log(meals=[_meal(calories="2100")]), WED, "on_target"),
        # About: a finished day below the band is not reached.
        (CALORIES, ABOUT_2200, Log(meals=[_meal(calories="1500")]), SUN, "not_reached"),
        # At least: a finished week short of its target is not reached.
        (RIDES, AT_LEAST_3, Log(training=[TrainingFact(MON, "ride")]),
         date(2026, 11, 30), "not_reached"),
        # At most: a complete amount within the limit is on target.
        (UPF, AT_MOST_1, Log(meals=[_meal(_portion("ultra_processed"))]), WED,
         "on_target"),
    ],
)  # fmt: skip
def test_complete_totals_are_judged_on_both_sides_of_the_target(
    rule, target, log, today, state
):
    first, last = (MON, SUN) if rule.period == "week" else (WED, WED)
    reading = habit_progress(
        rule, first, last, target=target, answer=None, log=log, today=today
    )
    assert reading.state == state


def test_an_estimate_in_a_portion_a_drink_or_a_day_total_marks_the_sum():
    portion = Log(
        meals=[_meal(_portion(calories="300", est=True), _portion(calories="200"))]
    )
    drink = Log(
        meals=[_meal(calories="500")],
        drinks=[DrinkFact(WED, Decimal(150), ("calories",))],
    )
    steps = Log(day_totals=[DayTotalFact(WED, "steps", Decimal(4100), ("value",))])

    def estimated(rule, log):
        return habit_progress(
            rule, WED, WED, target=None, answer=None, log=log, today=WED
        ).estimated

    assert estimated(CALORIES, portion)
    assert estimated(CALORIES, drink)
    assert estimated(STEPS_DAY, steps)
    assert not estimated(CALORIES, Log(meals=[_meal(calories="500")]))
