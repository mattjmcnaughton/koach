"""Plan item and outcome DTOs (T15, PLAN-1 to PLAN-7, TDD 5.5).

A plan item is a planned workout or planned rest on a local date. A planned
workout's exercises and set targets have a template's shape
(dtos/templates.py) and are sent whole: a revision replaces the list.
Outcomes are done, partly done, skipped (with an optional reason) or
replaced, linked to the entry that happened instead; no outcome means
unrecorded, never skipped.
"""

from datetime import date, datetime, time
from typing import Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from koach.domain.plans import OutcomeKind, PlanKind
from koach.domain.training import ActivityType
from koach.dtos.templates import WorkoutExerciseIn, WorkoutExerciseOut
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
