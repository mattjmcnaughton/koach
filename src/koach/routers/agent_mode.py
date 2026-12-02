"""The agent modes (T19, D20, T80): read them, and let the person change them.

Browser only: `CurrentUserDep` refuses any `Authorization` header, and the
services refuse any actor that is not the person on the web, so no agent can
read or change a mode here (constitution 4.1); agents read them in read_profile.
"""

from dataclasses import asdict

from fastapi import APIRouter, Response

from koach.dependencies import CurrentUserDep, Sessions, person_actor
from koach.dtos.stream import AgentModeIn, AgentModeOut, ExternalAgentModeIn
from koach.services import agent_mode

router = APIRouter(prefix="/api/agent-mode", tags=["agent mode"])


@router.get("")
async def read_agent_mode(
    user: CurrentUserDep, sessions: Sessions, response: Response
) -> AgentModeOut:
    """How far agents may write: the built-in agent's mode and outside agents'."""
    response.headers["Cache-Control"] = "no-store"
    modes = await agent_mode.read_agent_modes(sessions, person_actor(user))
    return AgentModeOut(**asdict(modes))


@router.put("")
async def set_agent_mode(
    body: AgentModeIn, user: CurrentUserDep, sessions: Sessions
) -> AgentModeOut:
    """Set the built-in agent's mode. Waits for one of its writes in flight."""
    modes = await agent_mode.change_agent_mode(
        sessions, person_actor(user), body.agent_mode
    )
    return AgentModeOut(**asdict(modes))


@router.put("/external")
async def set_external_agent_mode(
    body: ExternalAgentModeIn, user: CurrentUserDep, sessions: Sessions
) -> AgentModeOut:
    """Set outside agents' mode, for every API key and connection over MCP.

    Waits for an outside agent's write in flight.
    """
    modes = await agent_mode.change_agent_mode(
        sessions, person_actor(user), body.external_agent_mode, external=True
    )
    return AgentModeOut(**asdict(modes))
