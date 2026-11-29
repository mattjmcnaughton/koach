"""Reflection DTOs (T45, LOG-6, TDD R2 5.3).

No write DTO has a source field (constitution 1.4), and `extra="forbid"`
refuses one sent anyway. Only `id` and `local_date` are needed (1.8): each
rating is a whole number from 1 to 5, and `null` is unknown, never a middling
score (1.1). A reflection comes out as `reflection` on its entry.
"""

from datetime import date, time
from typing import Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from koach.models.reflections import RATINGS, Reflection

_Rating = Field(default=None, ge=1, le=5)
# The column takes any length; one request takes a long evening's writing.
_Note = Field(default=None, max_length=20_000)


class ReflectionValues(BaseModel):
    """The ratings and note; the record and edit bodies, and the tools, share them."""

    model_config = ConfigDict(extra="forbid")

    energy: int | None = _Rating
    mood: int | None = _Rating
    soreness: int | None = _Rating
    stress: int | None = _Rating
    sleep_quality: int | None = _Rating
    note: str | None = _Note

    def values(self) -> dict[str, object]:
        """The ratings and note, unset ones as None."""
        return {name: getattr(self, name) for name in ReflectionValues.model_fields}


class ReflectionIn(ReflectionValues):
    """Record a reflection. Only `id` and `local_date` are needed."""

    id: UUID
    local_date: date
    local_time: time | None = None


class ReflectionEdit(ReflectionValues):
    """The fields to set; a field left out keeps its value, `null` clears it."""

    local_date: date | None = None
    local_time: time | None = None

    @model_validator(mode="after")
    def _date_is_never_absent(self) -> Self:
        if "local_date" in self.model_fields_set and self.local_date is None:
            raise ValueError("an entry always has a date")
        return self

    def changes(self) -> dict[str, object]:
        """The fields sent: dates, ratings and note."""
        fields = {*ReflectionValues.model_fields, "local_date", "local_time"}
        return {name: getattr(self, name) for name in self.model_fields_set & fields}


class ReflectionOut(BaseModel):
    """Each rating 1 to 5 or `null`; `estimated` names the agent's estimates."""

    energy: int | None
    mood: int | None
    soreness: int | None
    stress: int | None
    sleep_quality: int | None
    note: str | None
    estimated: list[str]

    @classmethod
    def of(cls, reflection: Reflection) -> Self:
        return cls(
            **{name: getattr(reflection, name) for name in (*RATINGS, "note")},
            estimated=list(reflection.estimated),
        )
