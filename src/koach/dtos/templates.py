"""Workout template and set target DTOs (T14, D9, TDD 5.6).

A template's exercises and their set targets are sent whole: a save replaces
the old list. Loads and distances go in as decimal strings with their unit and
come out in metric, loads in kg and distances in metres. Reps are exact
(`reps_min` = `reps_max`), a range (`reps_min` < `reps_max`), or as many as
possible (`amrap`, with `reps_min` as an optional floor). A time or distance
exercise states `duration_seconds` or `distance` instead. Percentage loads
are R2's (TRN-7): R1 takes no `load_percent`, so sending one is refused.
"""

from datetime import datetime
from decimal import Decimal
from typing import Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from koach.domain.set_targets import LoadKind
from koach.domain.training import ActivityType, SetType
from koach.dtos.training import DistanceIn, LoadIn

_Reps = Field(default=None, ge=1, le=1000)


class SetTargetIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    set_type: SetType = "working"
    reps_min: int | None = _Reps
    reps_max: int | None = _Reps
    amrap: bool = False
    duration_seconds: int | None = Field(default=None, ge=1, le=86_400)
    distance: DistanceIn | None = None
    load: LoadIn | None = None
    rest_seconds: int | None = Field(default=None, ge=0, le=86_400)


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


class TemplateEdit(BaseModel):
    """The fields to set; left out keeps; `exercises` replaces the whole list."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=80)
    activity_type: ActivityType | None = None
    exercises: list[WorkoutExerciseIn] | None = Field(default=None, max_length=50)

    @model_validator(mode="after")
    def _never_null(self) -> Self:
        for name in ("name", "activity_type", "exercises"):
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"{name} can't be null")
        return self


class SetTargetOut(BaseModel):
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


class WorkoutExerciseOut(BaseModel):
    exercise_id: UUID
    sets: list[SetTargetOut]


class TemplateOut(BaseModel):
    id: UUID
    name: str
    activity_type: ActivityType
    created_at: datetime
    exercises: list[WorkoutExerciseOut]


class TemplatesOut(BaseModel):
    templates: list[TemplateOut]
