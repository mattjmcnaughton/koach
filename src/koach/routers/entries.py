"""Entries and measurements (T11): the person's own log, from the browser.

Agents record through the tool catalog (T19), which calls the same services
with an agent actor; these routes are the person's, so every write here has
the person as its source (constitution 1.4).
"""

from datetime import date, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Response, status
from fastapi.exceptions import RequestValidationError

from koach.dependencies import CurrentUserDep, Sessions
from koach.dtos.entries import (
    EntriesOut,
    EntryOut,
    MeasurementEdit,
    MeasurementIn,
    MeasurementOut,
    MeasurementValueIn,
)
from koach.dtos.food import DrinkOut, MealOut
from koach.middleware import request_id
from koach.services import entries
from koach.services.auth import CurrentUser
from koach.services.unit_of_work import Actor

router = APIRouter(prefix="/api", tags=["entries"])

# The longest span one read returns: a year, as Earlier pages a week at a time.
_MAX_SPAN = timedelta(days=366)


def _person(user: CurrentUser) -> Actor:
    return Actor(
        user_id=user.user_id,
        source="person",
        interface="web",
        request_id=request_id.get(),
    )


def _out(recorded: entries.RecordedEntry) -> EntryOut:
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
    )


def _quantity(value: MeasurementValueIn | None) -> entries.Quantity | None:
    return None if value is None else entries.Quantity(value.value, value.unit)


@router.get("/entries")
async def read_entries(
    user: CurrentUserDep,
    sessions: Sessions,
    response: Response,
    start: Annotated[date, Query(alias="from")],
    end: Annotated[date, Query(alias="to")],
) -> EntriesOut:
    """The User's entries dated `from` to `to` inclusive, oldest first."""
    if end < start or end - start > _MAX_SPAN:
        raise RequestValidationError(
            [{"loc": ("query", "to"), "msg": "on or after from, at most a year later"}]
        )
    response.headers["Cache-Control"] = "no-store"
    found = await entries.list_entries(sessions, user.user_id, start, end)
    return EntriesOut(entries=[_out(recorded) for recorded in found])


@router.get("/entries/{entry_id}")
async def read_entry(
    entry_id: UUID, user: CurrentUserDep, sessions: Sessions, response: Response
) -> EntryOut:
    response.headers["Cache-Control"] = "no-store"
    return _out(await entries.get_entry(sessions, user.user_id, entry_id))


@router.delete("/entries/{entry_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_entry(
    entry_id: UUID, user: CurrentUserDep, sessions: Sessions
) -> None:
    """Delete an entry of any kind. Deleting again changes nothing."""
    await entries.delete_entry(sessions, _person(user), entry_id)


@router.post("/measurements")
async def record_measurement(
    body: MeasurementIn, user: CurrentUserDep, sessions: Sessions
) -> EntryOut:
    """Record steps, sleep or body weight. Steps and sleep replace the day's."""
    recorded = await entries.record_measurement(
        sessions,
        _person(user),
        entry_id=body.id,
        kind=body.kind,
        local_date=body.local_date,
        local_time=body.local_time,
        quantity=_quantity(body.value),
    )
    return _out(recorded)


@router.patch("/measurements/{entry_id}")
async def edit_measurement(
    entry_id: UUID, body: MeasurementEdit, user: CurrentUserDep, sessions: Sessions
) -> EntryOut:
    """Change a measurement's date, time or value; `"value": null` clears it."""
    given = body.model_fields_set
    recorded = await entries.edit_measurement(
        sessions,
        _person(user),
        entry_id,
        local_date=body.local_date or entries.KEEP,
        local_time=body.local_time if "local_time" in given else entries.KEEP,
        quantity=_quantity(body.value) if "value" in given else entries.KEEP,
    )
    return _out(recorded)
