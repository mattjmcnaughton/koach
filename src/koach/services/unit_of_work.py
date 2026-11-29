"""One service operation is one transaction, with its actor set (ADR 0005, U3).

Every write runs inside `unit_of_work`. It sets the actor with `SET LOCAL`, so
the audit trigger in migration 0001 records who wrote each row and rejects a
write with no actor. Repositories never commit; leaving the block commits the
write and its audit rows together, and an exception rolls both back.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from sqlalchemy import delete, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from koach.db import async_session
from koach.models.users import User
from koach.repositories.base import ConflictError

Source = Literal["person", "agent", "device"]
Interface = Literal["web", "agent", "mcp"]

_UNIQUE_VIOLATION = "23505"

_SET_ACTOR = text(
    "SELECT set_config('koach.user_id', :user_id, true),"
    " set_config('koach.source', :source, true),"
    " set_config('koach.agent_id', :agent_id, true),"
    " set_config('koach.interface', :interface, true),"
    " set_config('koach.request_id', :request_id, true),"
    " set_config('koach.offer_id', :offer_id, true)"
)


@dataclass(frozen=True)
class Actor:
    """Who is writing, taken from the credential, never from the request (1.4)."""

    user_id: UUID
    source: Source
    interface: Interface
    agent_id: str | None = None
    request_id: str | None = None
    # Set only while the person applies an agent's offer (TDD R2 6.4): the
    # writes keep the agent as source, and their audit rows name the offer.
    offer_id: UUID | None = None

    def __post_init__(self) -> None:
        if (self.source == "agent") != bool(self.agent_id):
            raise ValueError("agent_id is set exactly when the source is an agent")
        if self.offer_id is not None and self.source != "agent":
            raise ValueError("offer_id is set only on the offering agent's actor")


async def set_actor(session: AsyncSession, actor: Actor) -> None:
    """Set the actor for the rest of the session's transaction.

    `unit_of_work` does this first; a transaction that learns its actor from
    a row it reads, such as redeeming an OAuth code, calls it once it knows.
    """
    await session.execute(
        _SET_ACTOR,
        {
            "user_id": str(actor.user_id),
            "source": actor.source,
            "agent_id": actor.agent_id or "",
            "interface": actor.interface,
            "request_id": actor.request_id or "",
            "offer_id": str(actor.offer_id or ""),
        },
    )


@asynccontextmanager
async def unit_of_work(
    actor: Actor, sessionmaker: async_sessionmaker[AsyncSession] = async_session
) -> AsyncIterator[AsyncSession]:
    """Run one service operation in one transaction as `actor`.

    A unique-index violation, such as a second current season, becomes
    `ConflictError` (constitution 3.4).
    """
    async with sessionmaker() as session:
        try:
            async with session.begin():
                await set_actor(session, actor)
                yield session
        except IntegrityError as error:
            if getattr(error.orig, "sqlstate", None) == _UNIQUE_VIOLATION:
                raise ConflictError("a unique rule would be broken") from error
            raise


async def delete_user(session: AsyncSession, user_id: UUID) -> None:
    """Delete all my data: remove the User row and, by cascade, everything.

    Call it inside `unit_of_work`, so the marker lasts only for that transaction.

    Sets the guarded marker that lets the cascade remove the User's rows and
    audit rows. The marker allows nothing else: a direct write to `audit_log`
    is still rejected, and only rows of this User are affected.
    """
    await session.execute(
        text("SELECT set_config('koach.deleting_user', :user_id, true)"),
        {"user_id": str(user_id)},
    )
    await session.execute(delete(User).where(User.id == user_id))
