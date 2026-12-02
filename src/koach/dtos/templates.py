"""Workout template and set target DTOs (T14, D9, TDD 5.6).

A template's exercises and their set targets are sent whole: a save replaces
the old list. Loads and distances go in as decimal strings with their unit and
come out in metric, loads in kg and distances in metres. Reps are exact
(`reps_min` = `reps_max`), a range (`reps_min` < `reps_max`), or as many as
possible (`amrap`, with `reps_min` as an optional floor). A time or distance
exercise states `duration_seconds` or `distance` instead. A load is `load`
(absolute, with its unit) or `load_percent` (TRN-7, T47), above 0 and at most
100; a percentage target reads back with `resolved`, its load for the
workout's date (dtos/training_maxes.py).
"""

from datetime import datetime
from decimal import Decimal
from typing import Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from koach.domain.set_targets import LoadKind, SegmentLabel
from koach.domain.training import ActivityType, DistanceUnit, SetType
from koach.dtos.training import DistanceIn, LoadIn
from koach.dtos.training_maxes import ResolvedLoadOut

_Reps = Field(default=None, ge=1, le=1000)


class PaceIn(BaseModel):
    """A target pace range in seconds per `unit`, the faster first, such as
    `{"min_seconds": 455, "max_seconds": 465, "unit": "mi"}` for 7:35–7:45/mi."""

    model_config = ConfigDict(extra="forbid")

    min_seconds: Decimal = Field(gt=0, le=3600, max_digits=12, decimal_places=6)
    max_seconds: Decimal = Field(gt=0, le=3600, max_digits=12, decimal_places=6)
    unit: DistanceUnit = "km"


class SetTargetIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    set_type: SetType = "working"
    reps_min: int | None = _Reps
    reps_max: int | None = _Reps
    amrap: bool = False
    duration_seconds: int | None = Field(default=None, ge=1, le=86_400)
    distance: DistanceIn | None = None
    load: LoadIn | None = None
    load_percent: Decimal | None = Field(
        default=None, gt=0, le=100, max_digits=8, decimal_places=4
    )
    rest_seconds: int | None = Field(default=None, ge=0, le=86_400)
    # A run segment's target pace and what the segment is (T73); a pace is
    # only for a distance exercise, such as Run.
    pace: PaceIn | None = None
    label: SegmentLabel | None = None


class WorkoutExerciseIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    exercise_id: UUID
    sets: list[SetTargetIn] = Field(min_length=1, max_length=30)


class TemplateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    name: str = Field(min_length=1, max_length=80)
    activity_type: ActivityType
    exercises: list[WorkoutExerciseIn] = Field(default_factory=list, max_length=50)
    # The goals its workouts count toward by default, and the focus among
    # them; a focus is counted toward even when left out of goal_ids (T72).
    focus_goal_id: UUID | None = None
    goal_ids: list[UUID] = Field(default_factory=list, max_length=50)


class TemplateEdit(BaseModel):
    """The fields to set; left out keeps; `exercises` replaces the whole list."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=80)
    activity_type: ActivityType | None = None
    exercises: list[WorkoutExerciseIn] | None = Field(default=None, max_length=50)
    # `goal_ids` replaces the list; `focus_goal_id: null` clears the focus.
    focus_goal_id: UUID | None = None
    goal_ids: list[UUID] | None = Field(default=None, max_length=50)

    @model_validator(mode="after")
    def _never_null(self) -> Self:
        for name in ("name", "activity_type", "exercises", "goal_ids"):
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"{name} can't be null")
        return self


class SetTargetOut(BaseModel):
    # Names it in a recorded set's `set_target_id` (T73).
    id: UUID
    set_type: SetType
    reps_min: int | None
    reps_max: int | None
    amrap: bool
    duration_seconds: int | None
    distance_m: Decimal | None
    load_kind: LoadKind | None
    load_kg: Decimal | None
    load_percent: Decimal | None
    rest_seconds: int | None
    # Seconds per km, the faster first; and warm_up, rep, jog or cool_down (T73).
    pace_min_s_per_km: Decimal | None = None
    pace_max_s_per_km: Decimal | None = None
    label: SegmentLabel | None = None
    # A percentage target's load, resolved on read; `null` for any other.
    resolved: ResolvedLoadOut | None = None


class WorkoutExerciseOut(BaseModel):
    exercise_id: UUID
    sets: list[SetTargetOut]


class TemplateExerciseOut(WorkoutExerciseOut):
    # The template's exercise: a progression rule's scope (T50).
    id: UUID


class TemplateOut(BaseModel):
    id: UUID
    name: str
    activity_type: ActivityType
    created_at: datetime
    exercises: list[TemplateExerciseOut]
    # The goals its workouts count toward, the focus first (T72).
    focus_goal_id: UUID | None = None
    goal_ids: list[UUID] = Field(default_factory=list)


class TemplatesOut(BaseModel):
    templates: list[TemplateOut]
