"""The agent modes: how far agents may write for the User (D20, AGT-20, TDD 8).

Read only refuses every agent write; Apply directly, the default, lets what
the person explicitly asks for be recorded at once; Ask first makes every
agent write an offer the person applies (TDD R2 6.2). The User has two (T80,
ADR 0020): `agent_mode` governs the built-in agent and its suggestion runs,
and `external_agent_mode` every outside agent over MCP, each API key and
OAuth connection alike. Only the person changes either, in the browser.

The catalog's write wrapper reads the mode with `mode_for_write` in the
write's own transaction, taking the profile row `FOR SHARE`; changing the mode
takes it `FOR UPDATE`, so a change waits for a write in flight and a write
never runs under a mode that has already changed (constitution 3.4).
"""

from dataclasses import dataclass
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


def _live_profile(user_id: UUID):
    return select(Profile).where(
        Profile.user_id == user_id, Profile.deleted_at.is_(None)
    )


def _column(external: bool):
    return Profile.external_agent_mode if external else Profile.agent_mode


async def mode_for_write(
    session: AsyncSession, user_id: UUID, *, external: bool = False
) -> AgentMode:
    """The mode, held `FOR SHARE` until the write's transaction ends.

    `external` reads the outside agents' mode, for a write over MCP.
    """
    mode = await session.scalar(
        _live_profile(user_id)
        .with_only_columns(_column(external))
        .with_for_update(read=True)
    )
    if mode is None:
        raise NotFoundError("This account has no profile yet. Sign in again.")
    return mode


@dataclass(frozen=True)
class AgentModes:
    """The built-in agent's mode and the outside agents' mode."""

    agent_mode: AgentMode
    external_agent_mode: AgentMode


async def read_agent_modes(
    sessions: async_sessionmaker[AsyncSession], actor: Actor
) -> AgentModes:
    """Both modes, for the person in the browser; agents read them in read_profile."""
    require_person_in_browser(actor)
    async with sessions() as session:
        profile = await session.scalar(_live_profile(actor.user_id))
    if profile is None:
        raise NotFoundError("This account has no profile yet. Sign in again.")
    return AgentModes(profile.agent_mode, profile.external_agent_mode)


async def change_agent_mode(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    mode: AgentMode,
    *,
    external: bool = False,
) -> AgentModes:
    """Set the built-in agent's mode, or with `external` the outside agents'.

    The person's own change, in the browser only: no agent can change either
    (constitution 4.1). Setting the same mode again writes nothing, so it adds
    no audit row.
    """
    require_person_in_browser(actor)
    async with unit_of_work(actor, sessions) as session:
        profile = await session.scalar(_live_profile(actor.user_id).with_for_update())
        if profile is None:
            raise NotFoundError("This account has no profile yet. Sign in again.")
        # Assigning the same value again writes nothing, so adds no audit row.
        if external and profile.external_agent_mode != mode:
            profile.external_agent_mode = mode
        elif not external and profile.agent_mode != mode:
            profile.agent_mode = mode
        return AgentModes(profile.agent_mode, profile.external_agent_mode)
