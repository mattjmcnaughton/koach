"""Chart series and habit streaks (T87, plan 4.6; Matt's rule of 2 Dec)."""

from datetime import date, timedelta
from decimal import Decimal
from uuid import uuid4

from koach.domain.goal_status import DayValue, RunFact, SetFact
from koach.domain.habit_progress import Log, MealFact, Reading
from koach.domain.recent_record import RecordedPeriod, mark_of
from koach.domain.seasons import Target
from koach.domain.series import (
    day_habit_weeks,
    e1rm_per_day,
    nutrient_per_day,
    pace_per_day,
    points,
    sessions_per_week,
    streak,
    week_habit_points,
)
from koach.domain.weekly_review import PeriodHit, hit_of

MON = date(2026, 11, 30)
OLD = date(2026, 11, 1)


def _period(first: date, last: date, state: str, **reading) -> RecordedPeriod:
    found = Reading(state, **reading)  # ty: ignore[invalid-argument-type]
    return RecordedPeriod(first, last, mark_of(found), found)


def _days(states: list[str], today: date, start: date = MON) -> list[PeriodHit]:
    """A daily check-in, one state a day from `start`; "off" is an off day."""
    off = {start + timedelta(days=i) for i, s in enumerate(states) if s == "off"}
    found = []
    for i, state in enumerate(states):
        day = start + timedelta(days=i)
        answer = {"reached": True, "not_reached": False}.get(state)
        p = _period(day, day, state, answer=answer)
        found.append(PeriodHit(day, day, hit_of(p, today, off, OLD)))
    return found


def _streak(hits: list[PeriodHit]) -> int:
    return streak([p.hit for p in hits])


def test_an_off_day_is_skipped_but_an_unrecorded_day_breaks_the_streak():
    sat = MON + timedelta(days=5)
    # Creatine reached Mon–Wed, off Thu, reached Fri: 4, read on Saturday.
    assert _streak(_days(["reached"] * 3 + ["off", "reached"], sat)) == 4
    # Thu not recorded instead of off: only Friday counts.
    assert _streak(_days(["reached"] * 3 + ["not_recorded", "reached"], sat)) == 1
    # Answered No breaks it too.
    assert _streak(_days(["reached"] * 3 + ["not_reached", "reached"], sat)) == 1


def test_today_in_progress_never_breaks_and_counts_once_reached():
    thu = MON + timedelta(days=3)
    assert _streak(_days(["reached"] * 3 + ["not_recorded"], thu)) == 3
    assert _streak(_days(["reached"] * 4, thu)) == 4
    # A day before the habit's first period ends the count, not a break, and
    # a value nothing can judge yet neither breaks nor extends it.
    assert streak([None, None, "reached"]) == 1
    assert streak(["reached", "recorded", "reached"]) == 2


def test_a_whole_off_week_of_a_week_habit_is_skipped():
    weeks = [MON - timedelta(days=7 * n) for n in (2, 1, 0)]
    off = {weeks[1] + timedelta(days=i) for i in range(7)}
    today = MON + timedelta(days=7)
    hits = []
    for monday in weeks:
        sunday = monday + timedelta(days=6)
        p = _period(monday, sunday, "reached", value=Decimal(3))
        if monday == weeks[1]:
            p = _period(monday, sunday, "not_reached", value=Decimal(0))
        hits.append(hit_of(p, today, off, OLD))
    assert hits == ["reached", "off", "reached"]
    assert streak(hits) == 2


def test_a_week_habit_at_2_of_3_is_a_bar_at_2_against_its_target_of_3():
    sun = MON + timedelta(days=6)
    before = MON - timedelta(days=7)
    reached = RecordedPeriod(
        before, MON - timedelta(days=1), "reached", Reading("reached", value=Decimal(3))
    )
    short = _period(MON, sun, "not_reached", value=Decimal(2), entries=2)
    unknown = _period(MON + timedelta(days=7), sun + timedelta(days=7), "not_recorded")
    target = Target(Decimal(3), "at_least")
    found = week_habit_points(
        [
            (reached, target, "reached"),
            (short, target, "missed"),
            (unknown, target, "not_recorded"),
        ]
    )
    assert [(p.on, p.value, p.target, p.reached) for p in found] == [
        (before, 3, 3, True),
        (MON, 2, 3, False),
    ]


def test_an_at_most_week_over_its_limit_is_never_drawn_as_reached():
    sun = MON + timedelta(days=6)
    over = _period(MON, sun, "over", value=Decimal(5), entries=5)
    under = _period(MON - timedelta(7), MON - timedelta(1), "on_target", value=1)
    limit = Target(Decimal(3), "at_most")
    found = week_habit_points([(under, limit, "reached"), (over, limit, "missed")])
    assert [(p.value, p.reached) for p in found] == [(1, True), (5, False)]


def test_a_day_habits_weeks_count_hits_of_the_days_judged_and_skip_empty_weeks():
    sun = MON + timedelta(days=13)
    hits = _days(
        ["reached", "reached", "off", "not_reached"]
        + ["not_recorded"] * 3
        # The second week: nothing recorded at all, so no bar, never 0.
        + ["not_recorded"] * 7,
        sun,
    )
    found = day_habit_weeks(hits)
    assert [(p.on, p.value, p.target, p.reached) for p in found] == [(MON, 2, 6, False)]


def test_points_leave_gaps_and_keep_only_the_span():
    values = [DayValue(MON + timedelta(days=d), Decimal(d)) for d in (0, 3, 9)]
    found = points(values, MON + timedelta(days=1), MON + timedelta(days=8))
    assert [p.on for p in found] == [MON + timedelta(days=3)]


def test_e1rm_and_pace_per_day_read_working_sets_and_long_enough_runs():
    bench, other = uuid4(), uuid4()
    sets = [
        SetFact(MON, bench, Decimal(100), 5),
        SetFact(MON, bench, Decimal(140), 5, warm_up=True),
        SetFact(MON, other, Decimal(200), 5),
        SetFact(MON, bench, None, 5),
    ]
    assert e1rm_per_day(sets, bench) == [DayValue(MON, Decimal("116.67"))]
    runs = [
        RunFact(MON, 2948, Decimal(10000)),
        RunFact(MON, 1200, Decimal(5000)),  # too short for a 10K
        RunFact(MON + timedelta(days=1), None, Decimal(12000)),  # time unknown
    ]
    assert pace_per_day(runs, Decimal(10000)) == [DayValue(MON, Decimal("294.8"))]


def test_sessions_per_week_are_zero_with_none_and_nutrients_unknown_with_none():
    sun = MON + timedelta(days=6)
    found = sessions_per_week([MON, MON + timedelta(days=2)], MON - timedelta(7), sun)
    assert [(p.on, p.value) for p in found] == [(MON - timedelta(7), 0), (MON, 2)]
    log = Log(meals=[MealFact(MON, totals={"protein": Decimal(40)})])
    protein = nutrient_per_day("protein", log, MON, MON + timedelta(days=1), sun)
    assert [(p.on, p.value) for p in protein] == [(MON, 40)]
