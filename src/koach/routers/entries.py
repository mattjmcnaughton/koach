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
from koach.domain.measurements import MeasurementKind
from koach.dtos.entries import (
    EntriesOut,
    EntryGoalsIn,
    EntryGoalsOut,
    EntryOut,
    MeasurementEdit,
    MeasurementIn,
    MeasurementValueIn,
    entry_goals_out,
    entry_out,
)
from koach.middleware import request_id
from koach.services import entries, goal_links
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


def _quantity(value: MeasurementValueIn | None) -> entries.Quantity | None:
    return None if value is None else entries.Quantity(value.value, value.unit)


@router.get("/entries")
async def read_entries(
    user: CurrentUserDep,
    sessions: Sessions,
    response: Response,
    start: Annotated[date, Query(alias="from")],
    end: Annotated[date, Query(alias="to")],
    measurement_kind: MeasurementKind | None = None,
    limit: Annotated[int | None, Query(ge=1, le=50)] = None,
) -> EntriesOut:
    """The User's entries dated `from` to `to` inclusive, oldest first: only
    measurements of `measurement_kind`, and only the newest `limit`, if given."""
    if end < start or end - start > _MAX_SPAN:
        raise RequestValidationError(
            [{"loc": ("query", "to"), "msg": "on or after from, at most a year later"}]
        )
    response.headers["Cache-Control"] = "no-store"
    found = await entries.list_entries(
        sessions, user.user_id, start, end, measurement_kind, limit
    )
    return EntriesOut(entries=[entry_out(recorded) for recorded in found])


@router.get("/entries/{entry_id}")
async def read_entry(
    entry_id: UUID, user: CurrentUserDep, sessions: Sessions, response: Response
) -> EntryOut:
    response.headers["Cache-Control"] = "no-store"
    return entry_out(await entries.get_entry(sessions, user.user_id, entry_id))


@router.delete("/entries/{entry_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_entry(
    entry_id: UUID, user: CurrentUserDep, sessions: Sessions
) -> None:
    """Delete an entry of any kind. Deleting again changes nothing."""
    await entries.delete_entry(sessions, _person(user), entry_id)


@router.put("/entries/{entry_id}/goals")
async def set_entry_goals(
    entry_id: UUID, body: EntryGoalsIn, user: CurrentUserDep, sessions: Sessions
) -> EntryGoalsOut:
    """Set the goals an entry served and its focus, or No goal (T72).

    Replaces its links; the same again changes nothing.
    """
    return entry_goals_out(
        await goal_links.set_entry_goals(
            sessions,
            _person(user),
            entry_id,
            goal_ids=body.goal_ids,
            focus_goal_id=body.focus_goal_id,
            none=body.none,
        )
    )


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
    return entry_out(recorded)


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
    return entry_out(recorded)
