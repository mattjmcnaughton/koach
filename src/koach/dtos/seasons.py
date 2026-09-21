"""API shapes for owner-scoped health seasons and goals."""

from __future__ import annotations

import uuid  # noqa: TC003 - Pydantic resolves annotations at runtime.
from datetime import date  # noqa: TC003
from typing import Annotated, Self

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    model_validator,
)


def _trim(value: object) -> object:
    return value.strip() if isinstance(value, str) else value


def _optional_text(value: object) -> object:
    value = _trim(value)
    return None if value == "" else value


SeasonName = Annotated[
    str,
    BeforeValidator(_trim),
    Field(strict=True, min_length=1, max_length=120),
]
GoalDescription = Annotated[
    str,
    BeforeValidator(_trim),
    Field(strict=True, min_length=1, max_length=500),
]
Strategy = Annotated[
    Annotated[str, Field(max_length=2000)] | None,
    BeforeValidator(_optional_text),
]


class ClosedModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SeasonWrite(ClosedModel):
    name: SeasonName
    starts_on: date
    ends_on: date | None = None

    @model_validator(mode="after")
    def valid_date_range(self) -> Self:
        if self.ends_on is not None and self.ends_on < self.starts_on:
            raise ValueError("end date must be on or after start date")
        return self


class SeasonCreate(SeasonWrite):
    pass


class SeasonUpdate(SeasonWrite):
    pass


class GoalCreate(ClosedModel):
    description: GoalDescription
    strategy: Strategy = None


class GoalUpdate(ClosedModel):
    description: GoalDescription | None = None
    strategy: Strategy = None

    @model_validator(mode="after")
    def require_change(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("at least one goal field is required")
        if "description" in self.model_fields_set and self.description is None:
            raise ValueError("description cannot be null")
        return self


class GoalDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    season_id: uuid.UUID
    description: str
    strategy: str | None


class SeasonDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    starts_on: date
    ends_on: date | None
    is_current: bool


class SeasonDetail(SeasonDTO):
    goals: list[GoalDTO]
