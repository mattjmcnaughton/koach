"""Reflections (T45, LOG-6): the person's own, from the browser.

A reflection is an entry: it is read, listed and deleted with the entry routes
(routers/entries.py). Agents reach the same services through the tool catalog
(services/tools/reflections.py), so every write here has the person as its
source (constitution 1.4).
"""

from uuid import UUID

from fastapi import APIRouter

from koach.dependencies import CurrentUserDep, Sessions
from koach.dtos.entries import EntryOut, entry_out
from koach.dtos.reflections import ReflectionEdit, ReflectionIn
from koach.middleware import request_id
from koach.services import reflections
from koach.services.auth import CurrentUser
from koach.services.unit_of_work import Actor

router = APIRouter(prefix="/api", tags=["reflections"])


def _person(user: CurrentUser) -> Actor:
    return Actor(
        user_id=user.user_id,
        source="person",
        interface="web",
        request_id=request_id.get(),
    )


@router.post("/reflections")
async def record_reflection(
    body: ReflectionIn, user: CurrentUserDep, sessions: Sessions
) -> EntryOut:
    """Record a reflection. Only its date is needed; a day may hold several."""
    recorded = await reflections.record_reflection(
        sessions,
        _person(user),
        entry_id=body.id,
        local_date=body.local_date,
        local_time=body.local_time,
        values=body.values(),
    )
    return entry_out(recorded)


@router.patch("/reflections/{entry_id}")
async def edit_reflection(
    entry_id: UUID, body: ReflectionEdit, user: CurrentUserDep, sessions: Sessions
) -> EntryOut:
    """Change a reflection's date, time, ratings or note; `null` clears one."""
    recorded = await reflections.edit_reflection(
        sessions, _person(user), entry_id, changes=body.changes()
    )
    return entry_out(recorded)
