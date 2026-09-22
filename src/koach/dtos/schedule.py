"""API shapes for dated training plans and schedule views."""

from __future__ import annotations

import re
import uuid  # noqa: TC003
from datetime import date, timedelta
from typing import Annotated, Any, Literal, Self

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, model_validator

from koach.dtos.common import OptionalLongText, trim_text
from koach.dtos.seasons import SeasonDetail  # noqa: TC001 - Pydantic resolves it.
from koach.dtos.training import (
    ActivityType,
    validate_performance,
    validate_prescription,
)

PlanName = Annotated[
    str,
    BeforeValidator(trim_text),
    Field(strict=True, min_length=1, max_length=120),
]
OptionalNote = OptionalLongText

DATE_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}")


def _business_date(value: object) -> date:
    if not isinstance(value, str) or DATE_PATTERN.fullmatch(value) is None:
        raise ValueError("date must be a literal ISO date (YYYY-MM-DD)")
    try:
        return date.fromisoformat(value)
    except ValueError as error:
        raise ValueError("date must be a valid calendar date") from error


BusinessDate = Annotated[date, BeforeValidator(_business_date)]


def _week_start(value: object) -> date:
    parsed = _business_date(value)
    if parsed > date.max - timedelta(days=6):
        raise ValueError("week start must leave room for seven dates")
    return parsed


WeekStart = Annotated[date, BeforeValidator(_week_start)]


class ClosedModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ScheduleWorkoutCreate(ClosedModel):
    season_id: uuid.UUID
    planned_on: BusinessDate
    template_id: uuid.UUID | None = None
    name: PlanName | None = None
    activity_type: ActivityType | None = None
    prescription: dict[str, Any] | None = None

    @model_validator(mode="after")
    def validate_mode(self) -> Self:
        direct = (self.name, self.activity_type, self.prescription)
        if self.template_id is not None:
            if any(value is not None for value in direct):
                raise ValueError("template plans cannot include direct workout fields")
            return self
        if any(value is None for value in direct):
            raise ValueError(
                "direct plans require name, activity_type, and prescription"
            )
        assert self.activity_type is not None and self.prescription is not None
        self.prescription = validate_prescription(
            self.activity_type, self.prescription
        ).to_storage()
        return self


class PlannedRestCreate(ClosedModel):
    season_id: uuid.UUID
    planned_on: BusinessDate


class WeekQuery(ClosedModel):
    starts_on: WeekStart | None = None


class RecordSkipped(ClosedModel):
    outcome: Literal["skipped"]
    reason: OptionalNote = None


class RecordSession(ClosedModel):
    session_id: uuid.UUID
    performed_on: BusinessDate
    performance: dict[str, Any] | None = None
    note: OptionalNote = None


class RecordCompleted(RecordSession):
    outcome: Literal["completed"]


class RecordPartial(RecordSession):
    outcome: Literal["partial"]


class RecordReplaced(RecordSession):
    outcome: Literal["replaced"]
    actual_name: PlanName
    actual_activity_type: ActivityType

    @model_validator(mode="after")
    def normalize_performance(self) -> Self:
        if self.performance is not None:
            self.performance = validate_performance(
                self.actual_activity_type, self.performance
            ).to_storage()
        return self


RecordWorkoutBody = Annotated[
    RecordCompleted | RecordPartial | RecordSkipped | RecordReplaced,
    Field(discriminator="outcome"),
]


class CorrectUnrecorded(ClosedModel):
    outcome: Literal["unrecorded"]
    discard_actual: bool = False


class CorrectSkipped(ClosedModel):
    outcome: Literal["skipped"]
    reason: OptionalNote = None
    discard_actual: bool = False


class CorrectSession(RecordSession):
    pass


class CorrectCompleted(CorrectSession):
    outcome: Literal["completed"]


class CorrectPartial(CorrectSession):
    outcome: Literal["partial"]


class CorrectReplaced(CorrectSession):
    outcome: Literal["replaced"]
    actual_name: PlanName
    actual_activity_type: ActivityType

    @model_validator(mode="after")
    def normalize_performance(self) -> Self:
        if self.performance is not None:
            self.performance = validate_performance(
                self.actual_activity_type, self.performance
            ).to_storage()
        return self


CorrectWorkoutBody = Annotated[
    CorrectCompleted
    | CorrectPartial
    | CorrectSkipped
    | CorrectReplaced
    | CorrectUnrecorded,
    Field(discriminator="outcome"),
]


class UnplannedSessionCreate(ClosedModel):
    session_id: uuid.UUID
    season_id: uuid.UUID
    performed_on: BusinessDate
    name: PlanName
    activity_type: ActivityType
    performance: dict[str, Any] | None = None
    note: OptionalNote = None

    @model_validator(mode="after")
    def normalize_performance(self) -> Self:
        if self.performance is not None:
            self.performance = validate_performance(
                self.activity_type, self.performance
            ).to_storage()
        return self


class UnplannedSessionUpdate(ClosedModel):
    performed_on: BusinessDate
    name: PlanName
    activity_type: ActivityType
    performance: dict[str, Any] | None = None
    note: OptionalNote = None

    @model_validator(mode="after")
    def normalize_performance(self) -> Self:
        if self.performance is not None:
            self.performance = validate_performance(
                self.activity_type, self.performance
            ).to_storage()
        return self


class TrainingSessionDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    performed_on: date
    name: str
    activity_type: ActivityType
    performance: dict[str, Any]
    note: str | None


class UnplannedTrainingSessionDTO(TrainingSessionDTO):
    season_id: uuid.UUID
    season_name: str


class PlannedWorkoutDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    season_id: uuid.UUID
    season_name: str
    template_id: uuid.UUID | None
    planned_on: date
    name: str
    activity_type: ActivityType
    prescription: dict[str, Any]
    outcome: Literal["completed", "partial", "skipped", "replaced"] | None
    outcome_note: str | None
    actual_session: TrainingSessionDTO | None = None

    @model_validator(mode="after")
    def valid_recorded_state(self) -> Self:
        if self.outcome is None:
            valid = self.outcome_note is None and self.actual_session is None
        elif self.outcome == "skipped":
            valid = self.actual_session is None
        else:
            valid = self.outcome_note is None and self.actual_session is not None
        if not valid:
            raise ValueError("outcome, reason, and actual session are inconsistent")
        return self


class PlannedRestDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    season_id: uuid.UUID
    season_name: str
    planned_on: date


class ScheduleDay(BaseModel):
    date: date
    planned_workouts: list[PlannedWorkoutDTO]
    planned_rest: PlannedRestDTO | None
    unplanned_sessions: list[UnplannedTrainingSessionDTO]


class TodayDTO(BaseModel):
    local_date: date
    current_season: SeasonDetail | None
    day: ScheduleDay


class WeekDTO(BaseModel):
    starts_on: date
    ends_on: date
    current_season: SeasonDetail | None
    days: list[ScheduleDay]


class PlannedHistoryEntry(BaseModel):
    kind: Literal["planned"] = "planned"
    effective_on: date
    workout: PlannedWorkoutDTO


class UnplannedHistoryEntry(BaseModel):
    kind: Literal["unplanned"] = "unplanned"
    effective_on: date
    session: UnplannedTrainingSessionDTO


HistoryEntry = PlannedHistoryEntry | UnplannedHistoryEntry


class HistoryDTO(BaseModel):
    entries: list[HistoryEntry]
