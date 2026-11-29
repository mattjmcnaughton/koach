"""Entry and measurement DTOs (T11, D9).

No write DTO has a source field (constitution 1.4): the server takes the
source from the credential, and `extra="forbid"` refuses one sent anyway.
Quantities go in as decimal strings with their unit and come out in metric:
steps as a count, sleep in hours, body weight in kilograms.
"""

from datetime import date, datetime, time
from decimal import Decimal
from typing import Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from koach.domain.measurements import MeasurementKind, MeasurementUnit, metric_value
from koach.dtos.food import DrinkOut, MealOut
from koach.models.entries import EntryKind, Source


class MeasurementValueIn(BaseModel):
    """A number with its unit, such as `{"value": "185.4", "unit": "lb"}`."""

    model_config = ConfigDict(extra="forbid")

    value: Decimal = Field(ge=0, max_digits=20, decimal_places=6, allow_inf_nan=False)
    unit: MeasurementUnit


class MeasurementIn(BaseModel):
    """Record a measurement. Only `id`, `kind` and `local_date` are needed."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    kind: MeasurementKind
    local_date: date
    local_time: time | None = None
    value: MeasurementValueIn | None = None

    @model_validator(mode="after")
    def _value_fits_kind(self) -> Self:
        if self.value is not None:
            metric_value(self.kind, self.value.value, self.value.unit)
        return self


class MeasurementEdit(BaseModel):
    """The fields to set; a field left out keeps its value, `null` clears it.

    The value is checked against the entry's kind when it is saved.
    """

    model_config = ConfigDict(extra="forbid")

    local_date: date | None = None
    local_time: time | None = None
    value: MeasurementValueIn | None = None

    @model_validator(mode="after")
    def _date_is_never_absent(self) -> Self:
        if "local_date" in self.model_fields_set and self.local_date is None:
            raise ValueError("an entry always has a date")
        return self


class MeasurementOut(BaseModel):
    kind: MeasurementKind
    value: Decimal | None
    estimated: list[str]


class EntryOut(BaseModel):
    """An entry; the field for its kind holds its values, such as `measurement`."""

    id: UUID
    kind: EntryKind
    local_date: date
    local_time: time | None
    source: Source
    agent_id: str | None
    # Koach, or the external agent's API key name (LOG-2). Set on reads; null
    # for the person's entries and in write responses.
    agent_name: str | None = None
    created_at: datetime
    measurement: MeasurementOut | None
    meal: MealOut | None = None
    drink: DrinkOut | None = None


class EntriesOut(BaseModel):
    entries: list[EntryOut]
