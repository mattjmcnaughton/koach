"""Season rules: periods, when a habit shows, and what a goal or habit may be.

Pure, with no database (constitution 3.2). The checks return problems as
`(field, problem)` pairs; the service turns them into a refusal.

A habit is judged over a period, a day or a Monday-to-Sunday week (NFR-5). A
period shows a habit when the period's last day is on or after `started_on`
and before `ended_on` (D2), so:
- a day habit removed on Wednesday shows through Tuesday;
- a week habit removed on Wednesday shows through last week;
- a habit added and removed on the same day shows nowhere;
- a week habit added on Wednesday shows from this week.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Literal, Protocol
from uuid import UUID

from koach.domain.dates import week_of
from koach.domain.food import Nutrient
from koach.domain.units import to_metric

Period = Literal["day", "week"]
GoalKind = Literal["reach", "keep"]
GoalReads = Literal["personal_record", "body_weight", "goal_values", "best_time"]
GoalDirection = Literal["at_least", "at_most", "between"]
LoadUnit = Literal["kg", "lb"]
Measure = Literal["check_in", "count", "amount"]
Matcher = Literal[
    "training", "reflections", "meals", "nutrient", "food_label", "measurement"
]
ActivityType = Literal["strength", "ride", "run", "walk", "ruck", "other"]
FoodLabel = Literal["vegetable", "fruit", "whole_grain", "legume", "ultra_processed"]
HabitMeasurementKind = Literal["steps", "sleep"]
TargetDirection = Literal["at_least", "at_most", "about"]

Problems = list[tuple[str, str]]


class HasEffectiveFrom(Protocol):
    @property
    def effective_from(self) -> date: ...


# A goal's columns fixed once it is added (SEA-2f); `goal_columns` returns them.
GOAL_FIXED = (
    "kind",
    "distance_m",
    "end_date",
    "reads",
    "exercise_id",
    "reps",
    "unit",
    "direction",
    "threshold",
    "threshold_high",
)


def period_of(period: Period, day: date) -> tuple[date, date]:
    """The first and last day of the period holding `day`."""
    return (day, day) if period == "day" else week_of(day)


def shows_in(
    period: Period, day: date, started_on: date, ended_on: date | None
) -> bool:
    """Whether something started and ended so shows in the period holding `day`."""
    _, last = period_of(period, day)
    return started_on <= last and (ended_on is None or last < ended_on)


def in_force[T: HasEffectiveFrom](rows: Sequence[T], last: date) -> T | None:
    """The latest of `rows`, oldest first, in force on `last` (D2)."""
    found = [row for row in rows if row.effective_from <= last]
    return found[-1] if found else None


@dataclass(frozen=True)
class Target:
    """A habit target: a value with its direction, or none (awareness only)."""

    value: Decimal | None = None
    direction: TargetDirection | None = None
    tolerance: Decimal | None = None

    def problems(self) -> Problems:
        found: Problems = []
        if (self.value is None) != (self.direction is None):
            found.append(("direction", "a target value and its direction go together"))
        if (self.direction == "about") != (self.tolerance is not None):
            found.append(
                ("tolerance", "a tolerance goes with an about target, and only with it")
            )
        for name in ("value", "tolerance"):
            number = getattr(self, name)
            if number is not None and number < 0:
                found.append((name, "zero or more"))
        return found


@dataclass(frozen=True)
class GoalReading:
    """What a goal reads and the threshold it compares with (D18)."""

    kind: GoalKind
    reads: GoalReads
    direction: GoalDirection
    threshold: Decimal
    threshold_high: Decimal | None = None
    # Body weight and loads: the unit the thresholds were entered in.
    load_unit: LoadUnit | None = None
    unit: str | None = None
    exercise_id: UUID | None = None
    reps: int | None = None
    # best_time: the distance it times, in metres.
    distance_m: Decimal | None = None
    end_date: date | None = None

    def problems(self, started_on: date) -> Problems:
        found: Problems = []
        if self.direction == "between":
            if self.kind != "keep":
                found.append(("direction", "between is for keep goals only"))
            if self.threshold_high is None:
                found.append(("threshold_high", "between needs a high threshold"))
            elif self.threshold_high <= self.threshold:
                found.append(("threshold_high", "greater than threshold"))
        elif self.threshold_high is not None:
            found.append(("threshold_high", "only between takes a high threshold"))
        if self.reads == "goal_values":
            if self.unit is None or not self.unit.strip():
                found.append(("unit", "a goal read from goal values names its unit"))
            if self.load_unit is not None:
                found.append(("load_unit", "goal values stay in the goal's own unit"))
        elif self.reads == "best_time":
            # A time over a distance: the threshold is seconds, never a load.
            if self.unit is not None:
                found.append(("unit", "a best time is in seconds"))
            if self.load_unit is not None:
                found.append(("load_unit", "a best time is in seconds"))
            if self.threshold <= 0:
                found.append(("threshold", "a time in seconds, more than zero"))
        else:
            if self.unit is not None:
                found.append(("unit", "only goals read from goal values name a unit"))
            if self.load_unit is None:
                found.append(("load_unit", "kg or lb"))
            if self.threshold < 0:
                found.append(("threshold", "zero or more"))
        if self.reads == "personal_record":
            if self.kind != "reach" or self.direction != "at_least":
                found.append(("reads", "a personal record is an at-least reach goal"))
            if self.exercise_id is None:
                found.append(
                    ("exercise_id", "a personal-record goal names an exercise")
                )
            if self.reps is None or self.reps < 1:
                found.append(("reps", "a personal-record goal names reps, 1 or more"))
        elif self.exercise_id is not None or self.reps is not None:
            found.append(("exercise_id", "only personal-record goals name an exercise"))
        if self.reads == "best_time":
            if self.kind != "reach" or self.direction != "at_most":
                found.append(("reads", "a best time is an at-most achievement"))
            if self.distance_m is None or self.distance_m <= 0:
                found.append(("distance_m", "a best-time goal names a distance in m"))
        elif self.distance_m is not None:
            found.append(("distance_m", "only best-time goals name a distance"))
        if self.end_date is not None and self.end_date < started_on:
            found.append(("end_date", "on or after the day the goal starts"))
        return found

    def columns(self) -> dict[str, object]:
        """The goal's fixed columns, thresholds in kg where it reads kg (6.2)."""

        def stored(value: Decimal | None) -> Decimal | None:
            if value is None or self.load_unit is None:
                return value
            return to_metric(value, self.load_unit)

        return {
            "kind": self.kind,
            "end_date": self.end_date,
            "reads": self.reads,
            "exercise_id": self.exercise_id,
            "reps": self.reps,
            "distance_m": self.distance_m,
            "unit": self.unit.strip() if self.unit else None,
            "direction": self.direction,
            "threshold": stored(self.threshold),
            "threshold_high": stored(self.threshold_high),
        }


# Each matcher's measure and the one parameter it takes (TDD 5.2); an amount's
# parameter is required, a count's optional.
_MATCHERS: dict[str, tuple[Measure, str | None]] = {
    "training": ("count", "activity_type"),
    "reflections": ("count", None),
    "meals": ("count", None),
    "nutrient": ("amount", "nutrient"),
    "food_label": ("amount", "food_label"),
    "measurement": ("amount", "measurement_kind"),
}
_PARAMETERS = ("activity_type", "nutrient", "food_label", "measurement_kind")


@dataclass(frozen=True)
class HabitMeasure:
    """A habit's period, measure and matcher with its parameter (D1)."""

    period: Period
    measure: Measure
    matcher: Matcher | None = None
    activity_type: ActivityType | None = None
    nutrient: Nutrient | None = None
    food_label: FoodLabel | None = None
    measurement_kind: HabitMeasurementKind | None = None

    def problems(self) -> Problems:
        given = {name for name in _PARAMETERS if getattr(self, name) is not None}
        if self.measure == "check_in":
            if self.matcher is not None:
                return [("matcher", "a check-in has no matcher")]
            return [(name, "a check-in takes no parameter") for name in sorted(given)]
        if self.matcher is None:
            return [("matcher", "a count or amount needs a matcher")]
        wanted, parameter = _MATCHERS[self.matcher]
        if self.measure != wanted:
            return [("measure", f"the {self.matcher} matcher is a {wanted}")]
        found: Problems = [
            (name, f"the {self.matcher} matcher does not take it")
            for name in sorted(given - {parameter})
        ]
        if wanted == "amount" and parameter not in given:
            found.append((str(parameter), f"the {self.matcher} matcher needs it"))
        return found
