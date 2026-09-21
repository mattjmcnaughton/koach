"""Validated workout prescription and performance documents."""

from __future__ import annotations

import re
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Any, Literal, Self

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

MAX_MEASUREMENT = Decimal("100000")
DECIMAL_PATTERN = re.compile(r"\d+(?:\.\d{1,3})?")

DurationMinutes = Annotated[int, Field(strict=True, ge=1, le=1440)]
Reps = Annotated[int, Field(strict=True, ge=1, le=1000)]
Name = Annotated[
    str,
    BeforeValidator(lambda value: value.strip() if isinstance(value, str) else value),
    Field(strict=True, min_length=1, max_length=120),
]


class ActivityType(StrEnum):
    """Workout kinds accepted by the v1 domain."""

    STRENGTH = "strength"
    RUN = "run"
    RIDE = "ride"
    RUCK = "ruck"
    WALK = "walk"
    OTHER = "other"


class DocumentModel(BaseModel):
    """Closed JSON document with a storage-oriented dump."""

    model_config = ConfigDict(extra="forbid")

    def to_storage(self) -> dict[str, Any]:
        """Return JSON-ready data with unknown optional values omitted."""
        return self.model_dump(mode="json", exclude_none=True)


class VersionedDocument(DocumentModel):
    schema_version: Literal[1]

    @field_validator("schema_version", mode="before")
    @classmethod
    def require_integer_version_one(cls, value: object) -> object:
        if type(value) is not int:  # bool is an int subclass in Python.
            raise ValueError("schema_version must be the integer 1")
        return value


class DecimalMeasurement(DocumentModel):
    value: str = Field(strict=True, max_length=32)

    @field_validator("value")
    @classmethod
    def validate_decimal_string(cls, value: str) -> str:
        if DECIMAL_PATTERN.fullmatch(value) is None:
            raise ValueError(
                "must be a plain decimal string with up to 3 decimal places"
            )
        return value


class Load(DecimalMeasurement):
    unit: Literal["kg", "lb"]
    basis: Literal["total", "per_hand"]

    @field_validator("value")
    @classmethod
    def validate_range(cls, value: str) -> str:
        if Decimal(value) > MAX_MEASUREMENT:
            raise ValueError("load must be at most 100000")
        return value


class Distance(DecimalMeasurement):
    unit: Literal["km", "mi"]

    @field_validator("value")
    @classmethod
    def validate_range(cls, value: str) -> str:
        number = Decimal(value)
        if number <= 0 or number > MAX_MEASUREMENT:
            raise ValueError("distance must be greater than 0 and at most 100000")
        return value


class PrescriptionSet(DocumentModel):
    reps: Reps | None = None
    load: Load | None = None


class PerformanceSet(DocumentModel):
    reps: Reps | None = None
    load: Load | None = None

    @model_validator(mode="after")
    def require_measurement(self) -> Self:
        if self.reps is None and self.load is None:
            raise ValueError("an actual set must include reps or load")
        return self


class PrescriptionExercise(DocumentModel):
    name: Name
    sets: list[PrescriptionSet] = Field(max_length=50)


class PerformanceExercise(DocumentModel):
    name: Name
    sets: list[PerformanceSet] = Field(max_length=50)


class StrengthPrescription(VersionedDocument):
    exercises: list[PrescriptionExercise] = Field(max_length=30)
    duration_minutes: DurationMinutes | None = None

    @model_validator(mode="after")
    def limit_total_sets(self) -> Self:
        if sum(len(exercise.sets) for exercise in self.exercises) > 300:
            raise ValueError("a workout may contain at most 300 sets")
        return self


class StrengthPerformance(VersionedDocument):
    exercises: list[PerformanceExercise] = Field(max_length=30)
    duration_minutes: DurationMinutes | None = None

    @model_validator(mode="after")
    def limit_total_sets(self) -> Self:
        if sum(len(exercise.sets) for exercise in self.exercises) > 300:
            raise ValueError("a workout may contain at most 300 sets")
        return self


class OtherActivityPrescription(VersionedDocument):
    duration_minutes: DurationMinutes | None = None
    distance: Distance | None = None


class OtherActivityPerformance(VersionedDocument):
    duration_minutes: DurationMinutes | None = None
    distance: Distance | None = None


Prescription = StrengthPrescription | OtherActivityPrescription
Performance = StrengthPerformance | OtherActivityPerformance


def validate_prescription(
    activity_type: ActivityType | str, data: object
) -> Prescription:
    """Validate a prescription using the owning workout's activity type."""
    kind = ActivityType(activity_type)
    model = (
        StrengthPrescription
        if kind is ActivityType.STRENGTH
        else OtherActivityPrescription
    )
    return model.model_validate(data)


def validate_performance(
    activity_type: ActivityType | str, data: object
) -> Performance:
    """Validate a performance using the owning session's activity type."""
    kind = ActivityType(activity_type)
    model = (
        StrengthPerformance
        if kind is ActivityType.STRENGTH
        else OtherActivityPerformance
    )
    return model.model_validate(data)
