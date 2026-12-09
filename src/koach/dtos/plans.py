"""Plan item and outcome DTOs (T15, PLAN-1 to PLAN-7, TDD 5.5).

A plan item is a planned workout or planned rest on a local date. A planned
workout's exercises and set targets have a template's shape
(dtos/templates.py) and are sent whole: a revision replaces the list.
Outcomes are done, partly done, skipped (with an optional reason) or
replaced, linked to the entry that happened instead; no outcome means
unrecorded, never skipped.
"""

from datetime import date, datetime, time
from decimal import Decimal
from typing import Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from koach.domain.plan_recording import MissKind, SuggestedOutcome
from koach.domain.plans import OutcomeKind, PlanKind
from koach.domain.training import ActivityType, SetType
from koach.dtos.templates import WorkoutExerciseIn, WorkoutExerciseOut
from koach.dtos.training import (
    DistanceIn,
    LoadIn,
    RecordedSetIn,
    RecordedSetOut,
    SplitIn,
    TrainingSessionOut,
)
from koach.models.entries import Source

_Name = Field(default=None, min_length=1, max_length=80)


class PlannedWorkoutIn(BaseModel):
    """Plan a workout: from `template_id`, or with a name and activity type.

    From a template, the workout copies its activity type and targets, and its
    name unless `name` is given.
    """

    model_config = ConfigDict(extra="forbid")

    id: UUID
    local_date: date
    local_time: time | None = None
    template_id: UUID | None = None
    name: str | None = _Name
    activity_type: ActivityType | None = None
    exercises: list[WorkoutExerciseIn] | None = Field(default=None, max_length=50)
    # The goals it counts toward and its focus (T72); from a template, the
    # template's unless given.
    focus_goal_id: UUID | None = None
    goal_ids: list[UUID] | None = Field(default=None, max_length=50)


class PlannedWorkoutEdit(BaseModel):
    """Revise an unrecorded planned workout; left out keeps; `exercises` replaces."""

    model_config = ConfigDict(extra="forbid")

    local_date: date | None = None
    local_time: time | None = None
    name: str | None = _Name
    activity_type: ActivityType | None = None
    exercises: list[WorkoutExerciseIn] | None = Field(default=None, max_length=50)
    # `goal_ids` replaces the list; `focus_goal_id: null` clears the focus.
    focus_goal_id: UUID | None = None
    goal_ids: list[UUID] | None = Field(default=None, max_length=50)

    @model_validator(mode="after")
    def _never_null(self) -> Self:
        for name in ("local_date", "name", "activity_type", "exercises", "goal_ids"):
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"{name} can't be null")
        return self


class PlannedRestIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    local_date: date


class OutcomeIn(BaseModel):
    """An outcome; `entry_id` names a training session already in the log."""

    model_config = ConfigDict(extra="forbid")

    outcome: OutcomeKind
    reason: str | None = Field(default=None, max_length=500)
    entry_id: UUID | None = None


class ProgramMarkOut(BaseModel):
    """The program run that planned a workout, shown "Strength block · week 4".

    It stays when the program is removed (Q17 default, awaiting Matt).
    """

    program_run_id: UUID
    program_id: UUID
    name: str
    week: int


class PlannedWorkoutOut(BaseModel):
    name: str
    activity_type: ActivityType
    template_id: UUID | None
    exercises: list[WorkoutExerciseOut]
    program: ProgramMarkOut | None = None
    # The goals it counts toward, the focus first (T72).
    focus_goal_id: UUID | None = None
    goal_ids: list[UUID] = Field(default_factory=list)


class OutcomeOut(BaseModel):
    outcome: OutcomeKind
    reason: str | None
    # The entry that fulfils or replaced it, and its date, which may differ
    # from the plan item's (PLAN-6).
    entry_id: UUID | None
    entry_local_date: date | None
    source: Source
    agent_id: str | None
    recorded_at: datetime


class PlanItemOut(BaseModel):
    id: UUID
    kind: PlanKind
    local_date: date
    local_time: time | None
    created_at: datetime
    workout: PlannedWorkoutOut | None
    outcome: OutcomeOut | None


class PlanItemsOut(BaseModel):
    plan_items: list[PlanItemOut]


# --- recording from the plan (T73) ---------------------------------------------


class PlanSetChangeIn(BaseModel):
    """One difference from the plan. `set` is the set's number among the
    exercise's sets in the plan, from 1; left out, the change adds a set.
    Give only what changed; `remove` drops the set."""

    model_config = ConfigDict(extra="forbid")

    exercise_id: UUID
    set: int | None = Field(default=None, ge=1, le=200)
    remove: bool = False
    set_type: SetType = "working"
    reps: int | None = Field(default=None, ge=0, le=1000)
    duration_seconds: int | None = Field(default=None, ge=0, le=86_400)
    distance: DistanceIn | None = None
    load: LoadIn | None = None


class PlanRecordIn(BaseModel):
    """Record the plan's sets, with only `changes` made (T73).

    `local_date` is the day it was done (the plan's date when left out); for
    `auto`, it and `activity_type` pick the one unrecorded planned workout.
    `outcome` left out records the suggested one. A run's distance and time
    are its segments' sums unless given, else its splits'. `splits` are the
    run's splits in order (mile splits, the last often shorter); a steady
    run's splits judge its pace.
    """

    model_config = ConfigDict(extra="forbid")

    id: UUID
    changes: list[PlanSetChangeIn] = Field(default_factory=list, max_length=200)
    outcome: SuggestedOutcome | None = None
    local_date: date | None = None
    activity_type: ActivityType | None = None
    local_time: time | None = None
    duration_seconds: int | None = Field(default=None, ge=0, le=86_400)
    distance: DistanceIn | None = None
    effort: int | None = Field(default=None, ge=1, le=10)
    note: str | None = Field(default=None, max_length=4000)
    splits: list[SplitIn] = Field(default_factory=list, max_length=200)


class SetFromPlanOut(BaseModel):
    """A recorded set against its plan, in the session's order: which values
    came from the plan unchanged, were changed, were said where the plan left
    them open, or stay unknown (`reps`, `duration_seconds`, `distance_m`,
    `load_kg`). An added set has no `set_target_id` or `set`."""

    set_target_id: UUID | None
    set: int | None
    from_plan: list[str]
    changed: list[str]
    stated: list[str]
    unknown: list[str]


class MissOut(BaseModel):
    """A working target not met. `planned` and `actual` are reps, kg, metres,
    seconds, or seconds per km for `pace`; both null when `not_done`."""

    exercise_id: UUID
    set: int
    kind: MissKind
    planned: Decimal | None
    actual: Decimal | None
    # A steady run's slow split, from 1, when its splits judged its pace.
    split: int | None = None


class PlanRecordingOut(BaseModel):
    session: TrainingSessionOut
    plan_item: PlanItemOut
    sets: list[SetFromPlanOut]
    # Done when every working target was met; the person confirms it.
    suggested_outcome: SuggestedOutcome
    misses: list[MissOut]


# --- live workouts (T74) --------------------------------------------------------


class WorkoutStartIn(BaseModel):
    """Start the planned workout live. `local_date` is the day it is done (the
    plan's date when left out); for `auto`, it and `activity_type` pick the one
    unrecorded planned workout. Its outcome is written on Finish."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    local_date: date | None = None
    activity_type: ActivityType | None = None
    local_time: time | None = None


class UnplannedStartIn(BaseModel):
    """Start a workout that wasn't planned."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    local_date: date
    activity_type: ActivityType
    local_time: time | None = None


class LiveSetIn(RecordedSetIn):
    """One ticked set. `position` orders it among the session's sets, as on
    the screen; left out, or already another set's, it goes last."""

    position: int | None = Field(default=None, ge=0, le=100_000)


class FinishGoalsIn(BaseModel):
    """Counts toward: goals with an optional focus among them, or `none`."""

    model_config = ConfigDict(extra="forbid")

    goal_ids: list[UUID] = Field(default_factory=list, max_length=50)
    focus_goal_id: UUID | None = None
    none: bool = False


class WorkoutFinishIn(BaseModel):
    """Finish a live workout. `outcome` left out records the suggested one;
    `goals` left out links the defaults (the plan's, and the achievements it
    can move)."""

    model_config = ConfigDict(extra="forbid")

    outcome: SuggestedOutcome | None = None
    effort: int | None = Field(default=None, ge=1, le=10)
    note: str | None = Field(default=None, max_length=4000)
    goals: FinishGoalsIn | None = None


class LastTimeOut(BaseModel):
    """An exercise's sets in the newest finished session that has it."""

    exercise_id: UUID
    local_date: date
    sets: list[RecordedSetOut]
    # The person's note on the exercise that session, if they wrote one.
    note: str | None = None


class LiveWorkoutOut(BaseModel):
    """A live workout: the session (`finished_at` null while in progress), the
    plan it started from as it reads now (null when unplanned), each ticked
    set against its plan, the suggested outcome, and last time. While in
    progress, the session's `goals` are the Counts toward Finish links unless
    changed; `fulfilled` is the plan item a finished one fulfils."""

    session: TrainingSessionOut
    plan_item: PlanItemOut | None
    sets: list[SetFromPlanOut]
    suggested_outcome: SuggestedOutcome | None
    misses: list[MissOut]
    last_time: list[LastTimeOut]
    fulfilled: UUID | None


class InProgressOut(BaseModel):
    """The workout in progress, or null."""

    workout: LiveWorkoutOut | None
