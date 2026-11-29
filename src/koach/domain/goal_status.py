"""Goal status: a goal's state worked out from its dated values (D18, TDD 7.2).

Pure, with no database (constitution 3.2), and computed on every read, never
stored (1.6): deleting the set, weigh-in or goal value that decided a status
changes it at once. Each goal reads one series of dated values, at most one a
day, which the helpers here build:
- a personal record: per day, the heaviest known load in a working set of the
  goal's exercise with at least `reps` known reps (`personal_records`);
- body weight: per day, that day's latest weigh-in (`latest_per_day`);
- goal values: the day's live goal value, one a day already.

Only days from `started_on` to the as-of date count. The as-of date is today,
or the day before `ended_on` for a removed goal. A day's value **meets** the
goal when it satisfies the direction against the threshold; `between` includes
both ends.

Nothing here counts how long a goal has held or since it slipped (SEA-12);
"N of M weeks recorded" counts recorded weeks, not a run.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from koach.domain.dates import week_of
from koach.domain.seasons import GoalDirection, GoalKind

GoalState = Literal[
    # Reach goals.
    "reached",
    "not_yet",
    "not_reached_by",
    # Keep goals.
    "holding",
    "slipped",
    "kept",
    "not_kept",
    # Keep goals with no value to judge.
    "not_known",
]
WeekState = Literal["held", "slipped", "not_recorded"]

# Season shows a keep goal's last 8 weeks (SEA-2g).
WEEKS_SHOWN = 8
# While its window runs, a keep goal reads its latest value in these days.
RECENT_DAYS = 14


@dataclass(frozen=True)
class DayValue:
    """A day's value: kg for loads and body weight, the goal's unit otherwise."""

    day: date
    value: Decimal
    estimated: bool = False


@dataclass(frozen=True)
class GoalRule:
    """What a goal's status reads: its kind, direction, threshold and dates."""

    kind: GoalKind
    direction: GoalDirection
    threshold: Decimal
    started_on: date
    threshold_high: Decimal | None = None
    end_date: date | None = None
    ended_on: date | None = None

    def as_of(self, today: date) -> date:
        """Today, or the day before the goal was removed (7.2)."""
        if self.ended_on is None:
            return today
        return min(today, self.ended_on - timedelta(days=1))

    def meets(self, value: Decimal) -> bool:
        if self.direction == "at_least":
            return value >= self.threshold
        if self.direction == "at_most":
            return value <= self.threshold
        assert self.threshold_high is not None, "a between goal has a high threshold"
        return self.threshold <= value <= self.threshold_high


@dataclass(frozen=True)
class WeekMark:
    """One week of a keep goal, clipped to its window; `value` decided it."""

    first: date
    last: date
    state: WeekState
    value: DayValue | None = None


@dataclass(frozen=True)
class GoalStatus:
    state: GoalState
    as_of: date
    # The value that decided the status: the reaching day's, the best so far,
    # or the latest for a keep goal; for not known, the last value if any.
    # None when there is none ("no sets", "no weigh-ins", "no values").
    value: DayValue | None = None
    # True when the value that decided the status is an estimate.
    estimated: bool = False
    # Keep goals: the window's weeks so far, the last 8, oldest first, and
    # how many of all its weeks so far were recorded.
    weeks: tuple[WeekMark, ...] = ()
    weeks_recorded: int | None = None
    weeks_total: int | None = None


# --- series -------------------------------------------------------------------


@dataclass(frozen=True)
class SetFact:
    """A recorded set, as a personal record reads it (TRN-8, SEA-2d).

    `load` is kg, the added load for a bodyweight-plus-added exercise; it and
    `reps` are None when not recorded (constitution 1.1).
    """

    day: date
    exercise_id: UUID
    load: Decimal | None
    reps: int | None
    warm_up: bool = False


def personal_records(
    sets: Iterable[SetFact], exercise_id: UUID, reps: int
) -> list[DayValue]:
    """Per day, the heaviest known load in a working set with at least `reps`.

    Warm-up sets, other exercises and unknown reps or loads never count.
    """
    best: dict[date, Decimal] = {}
    for s in sets:
        if (
            s.exercise_id != exercise_id
            or s.warm_up
            or s.load is None
            or s.reps is None
            or s.reps < reps
        ):
            continue
        if s.day not in best or s.load > best[s.day]:
            best[s.day] = s.load
    return [DayValue(day, value) for day, value in sorted(best.items())]


def latest_per_day(values: Iterable[DayValue]) -> list[DayValue]:
    """Each day's last value, given in the log's order, oldest first (LOG-5)."""
    latest: dict[date, DayValue] = {}
    for value in values:
        latest[value.day] = value
    return [latest[day] for day in sorted(latest)]


# --- status -------------------------------------------------------------------


def goal_status(rule: GoalRule, series: Sequence[DayValue], today: date) -> GoalStatus:
    """The goal's status as of today, from at most one value a day (7.2)."""
    as_of = rule.as_of(today)
    counted = sorted(
        (v for v in series if rule.started_on <= v.day <= as_of),
        key=lambda v: v.day,
    )
    if rule.kind == "reach":
        return _reach(rule, counted, as_of)
    return _keep(rule, counted, as_of)


def _decided(
    state: GoalState, as_of: date, value: DayValue | None = None, **weeks: Any
) -> GoalStatus:
    """A status, marked estimated exactly when the value that decided it is."""
    estimated = value is not None and value.estimated
    return GoalStatus(state, as_of, value, estimated, **weeks)


def _reach(rule: GoalRule, values: list[DayValue], as_of: date) -> GoalStatus:
    for value in values:
        if rule.meets(value.value):
            # The earliest day that meets it; it stays reached while it stands.
            return _decided("reached", as_of, value)
    pick = max if rule.direction == "at_least" else min
    best = pick(values, key=lambda v: v.value, default=None)
    late = rule.end_date is not None and as_of > rule.end_date
    return _decided("not_reached_by" if late else "not_yet", as_of, best)


def _weeks(rule: GoalRule, values: list[DayValue], as_of: date) -> list[WeekMark]:
    """The window's weeks up to the as-of date, Monday to Sunday, clipped."""
    last_day = as_of if rule.end_date is None else min(as_of, rule.end_date)
    marks: list[WeekMark] = []
    if last_day < rule.started_on:
        return marks
    monday, _ = week_of(rule.started_on)
    while monday <= last_day:
        first = max(monday, rule.started_on)
        last = monday + timedelta(days=6)
        if rule.end_date is not None:
            last = min(last, rule.end_date)
        in_week = [v for v in values if first <= v.day <= last]
        if not in_week:
            marks.append(WeekMark(first, last, "not_recorded"))
        else:
            # The week's latest day with a value decides it, so an earlier
            # slip in a week that ends held is not a slip.
            latest = in_week[-1]
            held = rule.meets(latest.value)
            marks.append(WeekMark(first, last, "held" if held else "slipped", latest))
        monday += timedelta(days=7)
    return marks


def _keep(rule: GoalRule, values: list[DayValue], as_of: date) -> GoalStatus:
    weeks = _weeks(rule, values, as_of)
    recorded = sum(1 for w in weeks if w.state != "not_recorded")
    shown: dict[str, Any] = {
        "weeks": tuple(weeks[-WEEKS_SHOWN:]),
        "weeks_recorded": recorded,
        "weeks_total": len(weeks),
    }
    if rule.end_date is not None and as_of > rule.end_date:
        if recorded == 0:
            return _decided("not_known", as_of, **shown)
        slipped = any(w.state == "slipped" for w in weeks)
        return _decided("not_kept" if slipped else "kept", as_of, **shown)
    recent = [v for v in values if v.day > as_of - timedelta(days=RECENT_DAYS)]
    if not recent:
        return _decided("not_known", as_of, values[-1] if values else None, **shown)
    latest = recent[-1]
    state: GoalState = "holding" if rule.meets(latest.value) else "slipped"
    return _decided(state, as_of, latest, **shown)
