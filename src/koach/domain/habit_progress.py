"""Habit progress for one period, worked out from the log (TDD 7.1, D1, D12).

Pure, with no database (constitution 3.2). Progress is computed on read and
never stored (1.6). In order:

1. A day habit on an off day reads off and is not judged (PLAN-9, 7.1 step 1).
2. A check-in reads the period's answer, or not answered (SEA-5).
3. Otherwise the entries dated in the period that the habit's matcher accepts.
   A count is how many there are, 0 with none (SEA-6).
4. An amount is the sum of their known values: not recorded with none known
   (SEA-6), estimated when any summed value is one (LOG-3), and incomplete when
   a matching entry lacks the value. A week of a day total (steps, sleep) is
   also incomplete for each day so far without one, other than an off day.
   Unknown is never 0 (1.1). Week habits count entries recorded on off days,
   against an unchanged target (PLAN-9).
5. The result is read against the target in force on the period's last day.
6. An incomplete amount is judged only where the gap cannot change the verdict
   (D12): every value is zero or more, so the true total is at least the known
   sum. It is green only once it meets an at-least target.
"""

from collections import Counter, defaultdict
from collections.abc import Collection, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from decimal import Decimal
from functools import cached_property
from typing import Literal

from koach.domain.seasons import (
    ActivityType,
    FoodLabel,
    HabitMeasurementKind,
    Matcher,
    Measure,
    Nutrient,
    Period,
    Target,
)

State = Literal[
    "not_recorded",  # grey: nothing known, or a check-in not answered
    "recorded",  # ink: a value with no target to judge it by
    "in_progress",  # ink: not reached yet, or a gap that could still change it
    "not_reached",  # ink: the period is over short of its target, or answered No
    "reached",  # green: an at-least target met, or a check-in answered Yes
    "on_target",  # green: within an at-most limit or an about band
    "over",  # honey: over an at-most limit or above an about band
    "off",  # faint: a day habit on an off day, not judged (PLAN-9)
]
# What lacks the value that makes an amount incomplete (9: "1 meal without portions").
Gap = Literal["portion", "meal", "drink", "day"]


@dataclass(frozen=True)
class HabitRule:
    """What a habit measures and since when (D1, D2)."""

    period: Period
    measure: Measure
    matcher: Matcher | None = None
    activity_type: ActivityType | None = None
    nutrient: Nutrient | None = None
    food_label: FoodLabel | None = None
    measurement_kind: HabitMeasurementKind | None = None


# --- what the log holds -------------------------------------------------------


@dataclass(frozen=True)
class TrainingFact:
    local_date: date
    # None when not known.
    activity_type: ActivityType | None = None


@dataclass(frozen=True)
class PortionFact:
    labels: Collection[str] = ()
    nutrients: dict[str, Decimal | None] = field(default_factory=dict)
    estimated: Collection[str] = ()


@dataclass(frozen=True)
class MealFact:
    """A meal: its portions, or for a meal without portions its own totals."""

    local_date: date
    portions: Sequence[PortionFact] = ()
    totals: dict[str, Decimal | None] = field(default_factory=dict)
    estimated: Collection[str] = ()


@dataclass(frozen=True)
class DrinkFact:
    local_date: date
    calories: Decimal | None = None
    estimated: Collection[str] = ()


@dataclass(frozen=True)
class DayTotalFact:
    """A day's steps (a count) or sleep (hours), LOG-5."""

    local_date: date
    kind: HabitMeasurementKind
    value: Decimal | None = None
    estimated: Collection[str] = ()


@dataclass(frozen=True)
class Log:
    """The User's live entries over the dates progress is read for."""

    training: Sequence[TrainingFact] = ()
    meals: Sequence[MealFact] = ()
    drinks: Sequence[DrinkFact] = ()
    day_totals: Sequence[DayTotalFact] = ()
    # Each reflection's date: a reflection is a point in time, so a day may
    # hold several (TDD R2 5.3).
    reflections: Sequence[date] = ()
    # The User's off days over those dates (PLAN-9).
    off_days: Collection[date] = frozenset()

    def within(self, first: date, last: date) -> "Log":
        """The entries dated `first` to `last`, with every off day kept.

        A streak reads up to a year of periods from one Log; picking each
        period's days from an index keeps that linear in the log, not the log
        times the periods.
        """
        days = self._days
        picked = [
            days[day]
            for offset in range((last - first).days + 1)
            if (day := first + timedelta(days=offset)) in days
        ]
        return Log(
            training=[t for log in picked for t in log.training],
            meals=[m for log in picked for m in log.meals],
            drinks=[d for log in picked for d in log.drinks],
            day_totals=[t for log in picked for t in log.day_totals],
            reflections=[r for log in picked for r in log.reflections],
            off_days=self.off_days,
        )

    @cached_property
    def _days(self) -> dict[date, "Log"]:
        """Each date's entries, in the log's order."""
        lists: dict[date, tuple[list, list, list, list, list]] = defaultdict(
            lambda: ([], [], [], [], [])
        )
        for t in self.training:
            lists[t.local_date][0].append(t)
        for m in self.meals:
            lists[m.local_date][1].append(m)
        for d in self.drinks:
            lists[d.local_date][2].append(d)
        for t in self.day_totals:
            lists[t.local_date][3].append(t)
        for r in self.reflections:
            lists[r][4].append(r)
        return {day: Log(*found) for day, found in lists.items()}


# --- the reading --------------------------------------------------------------


@dataclass(frozen=True)
class Reading:
    """A habit's progress for one period, and how it reads against its target."""

    state: State
    # A check-in's answer; None when not answered.
    answer: bool | None = None
    # A count, or an amount's known sum; None when nothing is known.
    value: Decimal | None = None
    # How many matching entries the period has (a check-in has none).
    entries: int = 0
    estimated: bool = False
    # What lacks a value; an amount with any gap is incomplete ("650+").
    gaps: dict[Gap, int] = field(default_factory=dict)

    @property
    def incomplete(self) -> bool:
        return bool(self.gaps)


@dataclass
class _Sum:
    known: list[Decimal] = field(default_factory=list)
    entries: int = 0
    estimated: bool = False
    gaps: Counter[Gap] = field(default_factory=Counter)

    def add(self, value: Decimal | None, estimated: bool, gap: Gap) -> None:
        if value is None:
            self.gaps[gap] += 1
        else:
            self.known.append(value)
            self.estimated |= estimated


def _in(day: date, first: date, last: date) -> bool:
    return first <= day <= last


def _count(rule: HabitRule, log: Log, first: date, last: date) -> Reading:
    dated = {"meals": [m.local_date for m in log.meals], "reflections": log.reflections}
    if (dates := dated.get(rule.matcher or "")) is not None:
        matched = [d for d in dates if _in(d, first, last)]
        return Reading("recorded", value=Decimal(len(matched)), entries=len(matched))
    sessions = [t for t in log.training if _in(t.local_date, first, last)]
    if rule.activity_type is not None and any(
        t.activity_type is None for t in sessions
    ):
        # A session of unknown type may or may not be one: unknown, never a guess.
        return Reading("not_recorded", entries=len(sessions))
    matched = [
        t
        for t in sessions
        if rule.activity_type is None or t.activity_type == rule.activity_type
    ]
    return Reading("recorded", value=Decimal(len(matched)), entries=len(matched))


def _nutrient(total: _Sum, nutrient: str, log: Log, first: date, last: date) -> None:
    for meal in log.meals:
        if not _in(meal.local_date, first, last):
            continue
        total.entries += 1
        if meal.portions:
            for portion in meal.portions:
                total.add(
                    portion.nutrients.get(nutrient),
                    nutrient in portion.estimated,
                    "portion",
                )
        else:
            total.add(meal.totals.get(nutrient), nutrient in meal.estimated, "meal")
    if nutrient == "calories":
        for drink in log.drinks:
            if _in(drink.local_date, first, last):
                total.entries += 1
                total.add(drink.calories, "calories" in drink.estimated, "drink")


def _food_label(total: _Sum, label: str, log: Log, first: date, last: date) -> None:
    # Only meals broken into portions count; one without leaves a gap (SEA-7).
    for meal in log.meals:
        if _in(meal.local_date, first, last):
            total.entries += 1
            labelled = sum(1 for p in meal.portions if label in p.labels)
            total.add(Decimal(labelled) if meal.portions else None, False, "meal")


def _day_total(
    total: _Sum,
    rule: HabitRule,
    log: Log,
    first: date,
    last: date,
    today: date,
) -> None:
    by_day = {
        t.local_date: t
        for t in log.day_totals
        if t.kind == rule.measurement_kind and _in(t.local_date, first, last)
    }
    total.entries = len(by_day)
    for fact in by_day.values():
        total.add(fact.value, "value" in fact.estimated, "day")
    if rule.period == "week":
        # A week's day so far without one is a gap, unless it is off (7.1 step 5).
        day = first
        while day <= min(last, today):
            if day not in by_day and day not in log.off_days:
                total.gaps["day"] += 1
            day += timedelta(days=1)


def _amount(rule: HabitRule, log: Log, first: date, last: date, today: date) -> Reading:
    total = _Sum()
    if rule.matcher == "nutrient":
        assert rule.nutrient is not None
        _nutrient(total, rule.nutrient, log, first, last)
    elif rule.matcher == "food_label":
        assert rule.food_label is not None
        _food_label(total, rule.food_label, log, first, last)
    else:
        _day_total(total, rule, log, first, last, today)
    gaps = dict(total.gaps)
    if not total.known:
        return Reading("not_recorded", entries=total.entries, gaps=gaps)
    return Reading(
        "recorded",
        value=sum(total.known, Decimal(0)),
        entries=total.entries,
        estimated=total.estimated,
        gaps=gaps,
    )


def _judged(reading: Reading, rule: HabitRule, target: Target, over: bool) -> State:
    """How a known value reads against a set target (7.1 steps 6 and 7)."""
    value, goal = reading.value, target.value
    assert value is not None and goal is not None
    tolerance = target.tolerance or Decimal(0)
    if target.direction == "at_least":
        if value >= goal:
            return "reached"
        return "not_reached" if over and not reading.incomplete else "in_progress"
    if target.direction == "at_most":
        if value > goal:
            return "over"
        if reading.incomplete:
            return "in_progress"
        if rule.measure == "count" and reading.entries == 0:
            # Nothing recorded stays within the limit only once the period ends.
            return "on_target" if over else "in_progress"
        return "on_target"
    if value > goal + tolerance:
        return "over"
    if reading.incomplete:
        return "in_progress"
    if value >= goal - tolerance:
        return "on_target"
    return "not_reached" if over else "in_progress"


def habit_progress(
    rule: HabitRule,
    first: date,
    last: date,
    *,
    target: Target | None,
    answer: bool | None,
    log: Log,
    today: date,
) -> Reading:
    """Progress for the period `first` to `last`, as of `today`.

    `target` is the one in force on `last`; `answer` the period's check-in.
    """
    if rule.period == "day" and first in log.off_days:
        return Reading("off")
    log = log.within(first, last)
    over = last < today
    if rule.measure == "check_in":
        if answer is None:
            return Reading("not_recorded")
        return Reading("reached" if answer else "not_reached", answer=answer)
    if rule.measure == "count":
        reading = _count(rule, log, first, last)
    else:
        reading = _amount(rule, log, first, last, today)
    if reading.value is None or target is None or target.value is None:
        return reading
    return replace(reading, state=_judged(reading, rule, target, over))
