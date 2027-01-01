"""Exercise and training session DTOs (T13, D9, TDD 5.6).

No write DTO has a source field (constitution 1.4), and `extra="forbid"`
refuses one sent anyway. Loads and distances go in as decimal strings with
their unit and come out in metric: loads in kg, distances in metres. Durations
are whole seconds. Every value but a session's activity type and date is
optional, and `null` means unknown, never 0 (constitution 1.1, 1.8).
"""

from datetime import date, datetime, time
from decimal import Decimal
from typing import Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from koach.domain.plans import FulfilOutcome
from koach.domain.training import (
    ActivityType,
    DistanceUnit,
    LoadConvention,
    LoadUnit,
    MeasuredBy,
    SetType,
)
from koach.dtos.entries import EntryGoalOut
from koach.models.entries import GoalLinks, Source

# Room for every metric value Koach stores, so one read back is accepted as
# sent: an exact lb-to-kg conversion adds up to 8 decimal places (135 lb is
# 61.23496995 kg), and the browser resends an untouched load in kg as stored.
_Number = Field(ge=0, max_digits=28, decimal_places=14, allow_inf_nan=False)
_Effort = Field(default=None, ge=1, le=10)
_Seconds = Field(default=None, ge=0, le=86_400)


class LoadIn(BaseModel):
    """A load with its unit, such as `{"value": "135", "unit": "lb"}`."""

    model_config = ConfigDict(extra="forbid")

    value: Decimal = _Number
    unit: LoadUnit


class DistanceIn(BaseModel):
    """A distance with its unit, such as `{"value": "3.1", "unit": "mi"}`."""

    model_config = ConfigDict(extra="forbid")

    value: Decimal = _Number
    unit: DistanceUnit


class SplitIn(BaseModel):
    """One split: its time over its distance, both known, such as a mile in
    7:41 as `{"duration_seconds": 461, "distance": {"value": "1", "unit": "mi"}}`.
    The last split may be shorter (the 0.2 mi left over)."""

    model_config = ConfigDict(extra="forbid")

    duration_seconds: int = Field(ge=1, le=86_400)
    distance: DistanceIn

    @model_validator(mode="after")
    def _distance_above_zero(self) -> Self:
        if self.distance.value <= 0:
            raise ValueError("a split's distance is above 0")
        return self


class SplitOut(BaseModel):
    duration_seconds: int
    distance_m: Decimal


class ExerciseIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    name: str = Field(min_length=1, max_length=80)
    load_convention: LoadConvention
    unit: LoadUnit
    measured_by: MeasuredBy = "reps"


class ExerciseEdit(BaseModel):
    """The fields to set; a field left out keeps its value."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=80)
    load_convention: LoadConvention | None = None
    unit: LoadUnit | None = None
    measured_by: MeasuredBy | None = None


class FormCuesIn(BaseModel):
    """The person's own cues, in order, replacing Koach's whole; `[]` hides
    them all and `null` goes back to Koach's. Blank cues are dropped; more
    than 6, or one over 80 characters, is refused."""

    model_config = ConfigDict(extra="forbid")

    cues: list[str] | None


class ExerciseNoteIn(BaseModel):
    """The person's note on an exercise in a session; blank or `null` clears it."""

    model_config = ConfigDict(extra="forbid")

    note: str | None = Field(max_length=4000)


class ExerciseNoteOut(BaseModel):
    exercise_id: UUID
    note: str


class ExerciseOut(BaseModel):
    id: UUID
    name: str
    load_convention: LoadConvention
    unit: LoadUnit
    measured_by: MeasuredBy
    seeded: bool
    # Which seeded exercise it is, such as "ruck", kept through a rename.
    seed_key: str | None
    # The form cues that show, in order: the person's own when they set them,
    # else Koach's for a seeded exercise; `form_cues_own` says which.
    form_cues: list[str]
    form_cues_own: bool


class ExercisesOut(BaseModel):
    exercises: list[ExerciseOut]


class RecordedSetIn(BaseModel):
    """One set: reps, seconds or distance, by its exercise; a distance
    exercise's set may give its seconds too, so a run segment has a pace.

    A bodyweight-plus-added set at bodyweight alone sends a load of 0 (TRN-5a);
    a load left out stays unknown.
    """

    model_config = ConfigDict(extra="forbid")

    exercise_id: UUID
    set_type: SetType = "working"
    reps: int | None = Field(default=None, ge=0, le=1000)
    duration_seconds: int | None = _Seconds
    distance: DistanceIn | None = None
    load: LoadIn | None = None
    effort: int | None = _Effort
    # The planned set it answers (T73), sent back as read so an edit keeps it.
    set_target_id: UUID | None = None


class TrainingSessionIn(BaseModel):
    """Record a session. Only `id`, `local_date` and `activity_type` are needed."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    local_date: date
    local_time: time | None = None
    activity_type: ActivityType
    duration_seconds: int | None = _Seconds
    distance: DistanceIn | None = None
    effort: int | None = _Effort
    note: str | None = Field(default=None, max_length=4000)
    sets: list[RecordedSetIn] = Field(default_factory=list, max_length=200)
    # A run's splits in order; its time and distance are their sums unless given.
    splits: list[SplitIn] = Field(default_factory=list, max_length=200)
    # A plan item this session fulfils, on any date (D6, PLAN-6), and the
    # outcome it records: done when left out.
    fulfils: UUID | None = None
    fulfils_outcome: FulfilOutcome | None = None


class TrainingSessionEdit(BaseModel):
    """The fields to set; left out keeps, `null` clears; `sets` replaces all."""

    model_config = ConfigDict(extra="forbid")

    local_date: date | None = None
    local_time: time | None = None
    activity_type: ActivityType | None = None
    duration_seconds: int | None = _Seconds
    distance: DistanceIn | None = None
    effort: int | None = _Effort
    note: str | None = Field(default=None, max_length=4000)
    sets: list[RecordedSetIn] | None = Field(default=None, max_length=200)
    # Replaces every split; [] clears them.
    splits: list[SplitIn] | None = Field(default=None, max_length=200)

    @model_validator(mode="after")
    def _required_are_never_absent(self) -> Self:
        for name in ("local_date", "activity_type", "sets", "splits"):
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"{name} can't be null")
        return self


class RecordedSetOut(BaseModel):
    # The set's own ID: a live workout ticks, edits and removes it by this (T74).
    id: UUID
    exercise_id: UUID
    set_type: SetType
    reps: int | None
    duration_seconds: int | None
    distance_m: Decimal | None
    load_kg: Decimal | None
    effort: int | None
    estimated_one_rep_max_kg: Decimal | None
    # The planned set it answers, a set target's `id` (T73).
    set_target_id: UUID | None = None


class TrainingSessionOut(BaseModel):
    id: UUID
    local_date: date
    local_time: time | None
    source: Source
    agent_id: str | None
    created_at: datetime
    activity_type: ActivityType
    duration_seconds: int | None
    distance_m: Decimal | None
    effort: int | None
    note: str | None
    estimated: list[str]
    sets: list[RecordedSetOut]
    # A run's splits in order, each its time over its distance.
    splits: list[SplitOut] = Field(default_factory=list)
    # Set only when a session is recorded on a date with unrecorded planned
    # rest: Koach offers to mark that rest replaced in one tap (PLAN-11).
    replace_rest_offer: UUID | None = None
    # The goals it served, its focus first, and whether that is settled (T72).
    goal_links: GoalLinks = "undecided"
    goals: list[EntryGoalOut] = Field(default_factory=list)
    # A live workout (T74): when it started, and when it finished; with no
    # `finished_at` it is in progress and not yet in the log.
    started_at: datetime | None = None
    finished_at: datetime | None = None
    # The person's note on each exercise in it.
    exercise_notes: list[ExerciseNoteOut] = Field(default_factory=list)


class TrainingSessionsOut(BaseModel):
    training_sessions: list[TrainingSessionOut]


class RecordOut(BaseModel):
    """One record; `amount` is reps, seconds or metres, by the exercise."""

    kind: str
    amount: Decimal | None
    sets: int | None
    load_kg: Decimal | None
    local_date: date


class ExerciseRecordsOut(BaseModel):
    exercise: ExerciseOut
    records: list[RecordOut]
