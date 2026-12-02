"""Entry and measurement DTOs (T11, D9).

No write DTO has a source field (constitution 1.4): the server takes the
source from the credential, and `extra="forbid"` refuses one sent anyway.
Quantities go in as decimal strings with their unit and come out in metric:
steps as a count, sleep in hours, body weight in kilograms.
"""

from datetime import date, datetime, time
from decimal import Decimal
from typing import TYPE_CHECKING, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from koach.domain.measurements import MeasurementKind, MeasurementUnit, metric_value
from koach.dtos.food import DrinkOut, MealOut
from koach.dtos.reflections import ReflectionOut
from koach.models.entries import EntryKind, GoalLinks, LinkSource, Source

if TYPE_CHECKING:
    from koach.services.entries import RecordedEntry
    from koach.services.goal_links import EntryGoals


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
    reflection: ReflectionOut | None = None


class EntriesOut(BaseModel):
    entries: list[EntryOut]


def entry_out(recorded: "RecordedEntry") -> EntryOut:
    """The API's entry: the person's routes return it, and the agent's tools."""
    entry, measurement = recorded.entry, recorded.measurement
    return EntryOut(
        id=entry.id,
        kind=entry.kind,
        local_date=entry.local_date,
        local_time=entry.local_time,
        source=entry.source,
        agent_id=entry.agent_id,
        agent_name=recorded.agent_name,
        created_at=entry.created_at,
        measurement=None
        if measurement is None
        else MeasurementOut(
            kind=measurement.kind,
            value=measurement.value,
            estimated=list(measurement.estimated),
        ),
        meal=None
        if recorded.meal is None
        else MealOut.of(recorded.meal, recorded.portions),
        drink=None if recorded.drink is None else DrinkOut.of(recorded.drink),
        reflection=None
        if recorded.reflection is None
        else ReflectionOut.of(recorded.reflection),
    )


class EntryGoalsIn(BaseModel):
    """The goals an entry served and its focus, or `none` for No goal (T72).

    The focus is counted toward even when left out of `goal_ids`. No goals and
    no `none` makes the entry undecided again.
    """

    model_config = ConfigDict(extra="forbid")

    goal_ids: list[UUID] = Field(default_factory=list, max_length=50)
    focus_goal_id: UUID | None = None
    none: bool = False

    @model_validator(mode="after")
    def _none_has_no_goals(self) -> Self:
        if self.none and (self.goal_ids or self.focus_goal_id is not None):
            raise ValueError("No goal links no goals; leave goal_ids out")
        return self


class EntryGoalOut(BaseModel):
    goal_id: UUID
    is_focus: bool
    # plan, inferred, person or agent.
    source: LinkSource


class EntryGoalsOut(BaseModel):
    """`goal_links` is undecided, linked or none (No goal); the focus first."""

    entry_id: UUID
    goal_links: GoalLinks
    goals: list[EntryGoalOut]


def entry_goals_out(found: "EntryGoals") -> EntryGoalsOut:
    return EntryGoalsOut(
        entry_id=found.entry_id,
        goal_links=found.goal_links,
        goals=[
            EntryGoalOut(goal_id=row.goal_id, is_focus=row.is_focus, source=row.source)
            for row in found.links
        ],
    )
