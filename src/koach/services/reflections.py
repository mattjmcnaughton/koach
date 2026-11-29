"""Reflections: record and edit how a day went (T45, LOG-1, LOG-6, TDD R2 5.3).

A reflection is an entry kind. It needs only its date (constitution 1.8): each
rating (energy, mood, soreness, stress, sleep quality) is 1 to 5 or absent,
and absent is unknown, never a middling score (1.1). A day may hold several,
since a reflection is a point in time. Reading, listing and deleting one are
the entry operations (services/entries.py).

Every write is one transaction through `unit_of_work`, with its source taken
from the actor (1.4). Recording takes a client-chosen ID, so repeating it
returns the original and different input is a conflict; an edit sets what is
given, so setting it again changes nothing (3.4).

Agents may record and edit any reflection, the person's too, as the agent mode
allows; the catalog's write wrapper enforces the mode (ADR 0008). An agent may
mark the ratings it estimated from the person's words; only the person's
write clears a mark (`domain.estimates`, 1.5).
"""

from collections.abc import Collection, Mapping
from datetime import date, time
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from koach.domain.estimates import marks_after
from koach.errors import AppError, NotFoundError
from koach.models.reflections import RATINGS
from koach.repositories.entries import EntryRepository, ReflectionRepository
from koach.services.entries import RecordedEntry
from koach.services.unit_of_work import Actor, unit_of_work

# What a reflection holds besides its date, time and marks.
REFLECTION_FIELDS: frozenset[str] = frozenset({*RATINGS, "note"})


class NotAReflectionError(AppError):
    status_code = 409
    code = "not_a_reflection"

    def __init__(self) -> None:
        super().__init__("This entry is not a reflection.")


def _checked(values: Mapping[str, object], marked: Collection[str]) -> None:
    unknown = set(values) - REFLECTION_FIELDS
    if unknown:
        raise ValueError(f"not a reflection field: {sorted(unknown)}")
    unmarkable = set(marked) - set(RATINGS)
    if unmarkable:
        raise ValueError(f"not an estimable reflection column: {sorted(unmarkable)}")


async def record_reflection(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    *,
    entry_id: UUID,
    local_date: date,
    local_time: time | None = None,
    values: Mapping[str, object] | None = None,
    estimated: Collection[str] = (),
) -> RecordedEntry:
    """Record a reflection; `values` holds the ratings and note given.

    `estimated` names the ratings an agent estimated; a person's are never
    marked.
    """
    given = dict(values or {})
    _checked(given, estimated)
    row = {name: given.get(name) for name in sorted(REFLECTION_FIELDS)}
    marks = marks_after((), row, estimated, by_person=actor.source == "person")
    async with unit_of_work(actor, sessions) as session:
        entry = await EntryRepository(session, actor.user_id).create(
            entry_id,
            kind="reflection",
            local_date=local_date,
            local_time=local_time,
            source=actor.source,
            agent_id=actor.agent_id,
        )
        reflection = await ReflectionRepository(session, actor.user_id).create(
            entry_id, local_date=local_date, **row, estimated=sorted(marks)
        )
    return RecordedEntry(entry, None, reflection=reflection)


async def edit_reflection(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    entry_id: UUID,
    *,
    changes: Mapping[str, object],
    estimated: Collection[str] = (),
) -> RecordedEntry:
    """Set the given fields; a value of None clears one.

    `changes` may hold local_date, local_time, the ratings and the note.
    """
    entry_changes = {
        name: changes[name] for name in ("local_date", "local_time") if name in changes
    }
    written = {
        name: value
        for name, value in changes.items()
        if name not in ("local_date", "local_time")
    }
    _checked(written, estimated)
    async with unit_of_work(actor, sessions) as session:
        entries = EntryRepository(session, actor.user_id)
        reflections = ReflectionRepository(session, actor.user_id)
        entry = await entries.get(entry_id)
        if entry is None:
            raise NotFoundError()
        reflection = await reflections.get(entry_id)
        if reflection is None:
            raise NotAReflectionError()
        # The entry's new date reaches the reflection through its foreign key.
        await entries.update(entry_id, **entry_changes)
        marks = marks_after(
            reflection.estimated,
            written,
            estimated,
            by_person=actor.source == "person",
        )
        if set(marks) != set(reflection.estimated):
            written["estimated"] = sorted(marks)
        await reflections.update(entry_id, **written)
        await session.refresh(entry)
        await session.refresh(reflection)
    return RecordedEntry(entry, None, reflection=reflection)
