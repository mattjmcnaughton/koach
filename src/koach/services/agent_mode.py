"""The agent mode: how far agents may write for the User (D20, AGT-20, TDD 8).

Read only refuses every agent write; Apply directly, the default, lets what
the person explicitly asks for be recorded at once; Ask first makes every
agent write an offer the person applies (TDD R2 6.2). Until offers come to
MCP in R3, Ask first refuses an external agent's writes (Q1 default, awaiting
Matt). The mode is the User's, so it governs the built-in agent and every
external agent alike, and only the person changes it, in the browser.

The catalog's write wrapper reads the mode with `mode_for_write` in the
write's own transaction, taking the profile row `FOR SHARE`; changing the mode
takes it `FOR UPDATE`, so a change waits for a write in flight and a write
never runs under a mode that has already changed (constitution 3.4).
"""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from koach.errors import AppError, NotFoundError
from koach.models.profiles import AgentMode, Profile
from koach.services.profile import require_person_in_browser
from koach.services.unit_of_work import Actor, unit_of_work


class AgentModeReadOnlyError(AppError):
    """An agent write while the User's agent mode is Read only."""

    status_code = 403
    code = "agent_mode_read_only"

    def __init__(self) -> None:
        super().__init__(
            "Your agent mode is Read only, so agents can read but not record. "
            "Change it in You."
        )


class AgentModeAskFirstMCPError(AppError):
    """An external agent's write while the agent mode is Ask first (Q1 default)."""

    status_code = 403
    code = "agent_mode_ask_first_mcp"

    def __init__(self) -> None:
        super().__init__("Ask first: make this change in Koach.")


def _live_profile(user_id: UUID):
    return select(Profile).where(
        Profile.user_id == user_id, Profile.deleted_at.is_(None)
    )


async def mode_for_write(session: AsyncSession, user_id: UUID) -> AgentMode:
    """The mode, held `FOR SHARE` until the write's transaction ends."""
    mode = await session.scalar(
        _live_profile(user_id)
        .with_only_columns(Profile.agent_mode)
        .with_for_update(read=True)
    )
    if mode is None:
        raise NotFoundError("This account has no profile yet. Sign in again.")
    return mode


async def read_agent_mode(
    sessions: async_sessionmaker[AsyncSession], actor: Actor
) -> AgentMode:
    """The mode, for the person in the browser; agents read it in read_profile."""
    require_person_in_browser(actor)
    async with sessions() as session:
        mode = await session.scalar(
            _live_profile(actor.user_id).with_only_columns(Profile.agent_mode)
        )
    if mode is None:
        raise NotFoundError("This account has no profile yet. Sign in again.")
    return mode


async def change_agent_mode(
    sessions: async_sessionmaker[AsyncSession], actor: Actor, mode: AgentMode
) -> AgentMode:
    """Set the User's agent mode: the person's own change, in the browser only.

    No agent can change it (constitution 4.1). Setting the same mode again
    writes nothing, so it adds no audit row.
    """
    require_person_in_browser(actor)
    async with unit_of_work(actor, sessions) as session:
        profile = await session.scalar(_live_profile(actor.user_id).with_for_update())
        if profile is None:
            raise NotFoundError("This account has no profile yet. Sign in again.")
        if profile.agent_mode != mode:
            profile.agent_mode = mode
    return mode
