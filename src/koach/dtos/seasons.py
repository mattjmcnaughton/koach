"""Season, goal, system, habit, habit target and check-in DTOs (T16, D9).

No write DTO has a source field (constitution 1.4), and `extra="forbid"`
refuses one sent anyway, as it refuses changing a goal's fixed fields through
an edit (SEA-2f). Body weight thresholds go in with `load_unit`, kg or lb, and
come out in kg; a goal-values threshold is in the goal's own `unit`. Decimals
travel as strings.

Each write's fields are one `*Fields` model, shared by the API body, which adds
the client-chosen `id`, and by its catalog tool, which derives the ID from the
Turn (services/tools/seasons.py), so the two cannot drift (ADR 0008).
"""

from datetime import date
from decimal import Decimal
from typing import TYPE_CHECKING, Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from koach.domain.seasons import (
    ActivityType,
    FoodLabel,
    GoalDirection,
    GoalKind,
    GoalReading,
    GoalReads,
    HabitMeasure,
    HabitMeasurementKind,
    LoadUnit,
    Matcher,
    Measure,
    Nutrient,
    Period,
    Target,
    TargetDirection,
)
from koach.models.seasons import Season, Source

if TYPE_CHECKING:
    from koach.services.seasons import SeasonView

Title = Annotated[str, Field(max_length=200)]
Line = Annotated[str | None, Field(max_length=500)]
Number = Annotated[Decimal, Field(max_digits=20, decimal_places=6, allow_inf_nan=False)]


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SeasonFields(_In):
    name: Title
    starts_on: date
    ends_on: date | None = None
    # Also make it the current season.
    current: bool = False


class SeasonIn(SeasonFields):
    id: UUID


class SeasonEdit(_In):
    """The fields to set; a field left out keeps its value."""

    name: Title | None = None
    starts_on: date | None = None
    ends_on: date | None = None


class FirstSystemFields(_In):
    title: Title
    when_where: Line = None


class FirstSystemIn(FirstSystemFields):
    id: UUID


class GoalFields(_In):
    """A goal (SEA-2). `reads: personal_record` names an exercise measured by reps."""

    season_id: UUID
    title: Title
    identity: Line = None
    started_on: date | None = None
    kind: GoalKind
    reads: GoalReads
    direction: GoalDirection
    threshold: Number
    threshold_high: Number | None = None
    # body_weight: "kg" or "lb". goal_values: leave out and name `unit`.
    load_unit: LoadUnit | None = None
    unit: Annotated[str | None, Field(max_length=40)] = None
    exercise_id: UUID | None = None
    reps: Annotated[int | None, Field(ge=1)] = None
    end_date: date | None = None


class GoalIn(GoalFields):
    """Add a goal with its first system (SEA-2)."""

    id: UUID
    first_system: FirstSystemIn


class GoalEdit(_In):
    """A goal's title and identity line; nothing else changes once added."""

    title: Title | None = None
    identity: Line = None


class SystemFields(_In):
    goal_id: UUID
    title: Title
    when_where: Line = None
    started_on: date | None = None


class SystemIn(SystemFields):
    id: UUID


class SystemEdit(_In):
    title: Title | None = None
    when_where: Line = None


class TargetIn(_In):
    """A habit target; leave `value` and `direction` out for none."""

    value: Number | None = None
    direction: TargetDirection | None = None
    tolerance: Number | None = None


class HabitFields(_In):
    system_id: UUID
    title: Title
    cue: Line = None
    started_on: date | None = None
    period: Period
    measure: Measure
    matcher: Matcher | None = None
    activity_type: ActivityType | None = None
    nutrient: Nutrient | None = None
    food_label: FoodLabel | None = None
    measurement_kind: HabitMeasurementKind | None = None
    target: TargetIn | None = None


class HabitIn(HabitFields):
    id: UUID


class HabitEdit(_In):
    """A habit's title and cue, or another system of the same goal to move to."""

    title: Title | None = None
    cue: Line = None
    system_id: UUID | None = None


class CheckInIn(_In):
    id: UUID
    answer: bool


def reading(body: GoalFields) -> GoalReading:
    return GoalReading(
        kind=body.kind,
        reads=body.reads,
        direction=body.direction,
        threshold=body.threshold,
        threshold_high=body.threshold_high,
        load_unit=body.load_unit,
        unit=body.unit,
        exercise_id=body.exercise_id,
        reps=body.reps,
        end_date=body.end_date,
    )


def measure(body: HabitFields) -> HabitMeasure:
    return HabitMeasure(
        period=body.period,
        measure=body.measure,
        matcher=body.matcher,
        activity_type=body.activity_type,
        nutrient=body.nutrient,
        food_label=body.food_label,
        measurement_kind=body.measurement_kind,
    )


def target(body: TargetIn) -> Target:
    return Target(body.value, body.direction, body.tolerance)


class _Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class SeasonOut(_Out):
    id: UUID
    name: str
    starts_on: date
    ends_on: date | None
    current: bool


def season_out(season: Season) -> SeasonOut:
    return SeasonOut(
        id=season.id,
        name=season.name,
        starts_on=season.starts_on,
        ends_on=season.ends_on,
        current=season.is_current,
    )


class SeasonsOut(BaseModel):
    seasons: list[SeasonOut]


class GoalOut(_Out):
    id: UUID
    season_id: UUID
    title: str
    identity: str | None
    position: int
    started_on: date
    ended_on: date | None
    kind: GoalKind
    end_date: date | None
    reads: GoalReads
    exercise_id: UUID | None
    reps: int | None
    unit: str | None
    direction: GoalDirection
    # kg for body weight and loads; the goal's own unit for goal values.
    threshold: Decimal
    threshold_high: Decimal | None


class SystemOut(_Out):
    id: UUID
    goal_id: UUID
    title: str
    when_where: str | None
    position: int
    started_on: date
    ended_on: date | None


class HabitOut(_Out):
    id: UUID
    system_id: UUID
    title: str
    cue: str | None
    position: int
    started_on: date
    ended_on: date | None
    period: Period
    measure: Measure
    matcher: Matcher | None
    activity_type: ActivityType | None
    nutrient: Nutrient | None
    food_label: FoodLabel | None
    measurement_kind: HabitMeasurementKind | None


class TargetOut(_Out):
    habit_id: UUID
    effective_from: date
    value: Decimal | None
    direction: TargetDirection | None
    tolerance: Decimal | None


class CheckInOut(_Out):
    id: UUID
    habit_id: UUID
    period_start: date
    answer: bool
    # Who first answered this period; a changed answer keeps it (ADR 0008).
    source: Source
    agent_id: str | None


class GoalAddedOut(BaseModel):
    goal: GoalOut
    system: SystemOut


class HabitAddedOut(BaseModel):
    habit: HabitOut
    target: TargetOut | None


class HabitNode(BaseModel):
    habit: HabitOut
    period_start: date
    period_end: date
    # The target in force on the period's last day, if any.
    target: TargetOut | None
    # Check-in habits: the period's answer, absent when unanswered (SEA-5).
    check_in: CheckInOut | None


class SystemNode(BaseModel):
    system: SystemOut
    habits: list[HabitNode]


class GoalNode(BaseModel):
    goal: GoalOut
    systems: list[SystemNode]


class SeasonTreeOut(BaseModel):
    season: SeasonOut
    on: date
    goals: list[GoalNode]


class CurrentSeasonOut(BaseModel):
    """The current season's tree, or `null` when no season is current."""

    current: SeasonTreeOut | None


def tree_out(view: "SeasonView") -> SeasonTreeOut:
    return SeasonTreeOut(
        season=season_out(view.season),
        on=view.on,
        goals=[
            GoalNode(
                goal=GoalOut.model_validate(g.goal),
                systems=[
                    SystemNode(
                        system=SystemOut.model_validate(s.system),
                        habits=[
                            HabitNode(
                                habit=HabitOut.model_validate(h.habit),
                                period_start=h.period_start,
                                period_end=h.period_end,
                                target=None
                                if h.target is None
                                else TargetOut.model_validate(h.target),
                                check_in=None
                                if h.check_in is None
                                else CheckInOut.model_validate(h.check_in),
                            )
                            for h in s.habits
                        ],
                    )
                    for s in g.systems
                ],
            )
            for g in view.goals
        ],
    )
