"""Instructions: the person's own document of how agents should work with them.

TDD 8b, AGT-23, ADR 0008. Every agent reads it, and the built-in agent follows
it each Turn below its own rules; only the person changes it, so an agent, or
an injection that reaches one, cannot plant text later Turns obey. An agent
offers a change with `edit_instructions`, which is always drafted (TDD R2
6.6); the write refuses every agent actor here except one with `offer_id`
set, which only the person's Apply and drafting's rolled-back dry run
create (`require_person_or_offer`).

Repeat-safe (constitution 3.4): a save names the revision it was edited from,
and one from any other revision is `409 stale_revision`, so two tabs cannot
silently overwrite each other. Saving the text already stored writes nothing,
whatever revision it names, so a repeated save adds no audit row.

The text is never logged or traced (constitution 8.2).
"""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from koach.errors import AppError
from koach.models.agent_instructions import AgentInstructions
from koach.services.profile import require_person_or_offer
from koach.services.unit_of_work import Actor, unit_of_work


class StaleRevisionError(AppError):
    """Edited from a revision that is no longer the stored one."""

    status_code = 409
    code = "stale_revision"

    def __init__(self) -> None:
        super().__init__(
            "This changed since you opened it. Reload it, then save your change again."
        )


@dataclass(frozen=True)
class Instructions:
    text: str
    revision: int
    updated_at: datetime | None


_EMPTY = Instructions(text="", revision=0, updated_at=None)


def _of(row: AgentInstructions | None) -> Instructions:
    if row is None:
        return _EMPTY
    return Instructions(row.text, row.revision, row.updated_at)


async def get_instructions(
    sessions: async_sessionmaker[AsyncSession], user_id: UUID
) -> Instructions:
    """The User's Instructions; empty at revision 0 until the first save."""
    async with sessions() as session:
        return _of(await session.get(AgentInstructions, user_id))


async def save_instructions(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    text: str,
    expected_revision: int,
) -> Instructions:
    """Replace the Instructions, edited from `expected_revision`.

    The person's own save, or an agent's offer they apply.
    """
    require_person_or_offer(actor)
    async with unit_of_work(actor, sessions) as session:
        row = await _locked(session, actor.user_id)
        if row is None:
            if text == "":
                return _EMPTY
            if expected_revision != 0:
                raise StaleRevisionError()
            created = await session.scalar(
                insert(AgentInstructions)
                .values(user_id=actor.user_id, text=text, revision=1)
                .on_conflict_do_nothing(index_elements=["user_id"])
                .returning(AgentInstructions)
            )
            if created is not None:
                return _of(created)
            # A first save in another tab won; this one was edited from before it.
            row = await _locked(session, actor.user_id)
            assert row is not None
        if row.text == text:
            return _of(row)
        if row.revision != expected_revision:
            raise StaleRevisionError()
        row.text = text
        row.revision += 1
        row.updated_at = func.now()
        await session.flush()
        await session.refresh(row)
        return _of(row)


async def _locked(session: AsyncSession, user_id: UUID) -> AgentInstructions | None:
    return await session.get(
        AgentInstructions, user_id, with_for_update=True, populate_existing=True
    )
