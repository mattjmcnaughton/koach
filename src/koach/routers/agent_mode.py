"""The agent mode (T19, D20): read it, and let the person change it.

Browser only: `CurrentUserDep` refuses any `Authorization` header, and the
services refuse any actor that is not the person on the web, so no agent can
read or change the mode here (constitution 4.1); agents read it in read_profile.
"""

from fastapi import APIRouter, Response

from koach.dependencies import CurrentUserDep, Sessions, person_actor
from koach.dtos.stream import AgentModeIn, AgentModeOut
from koach.services import agent_mode

router = APIRouter(prefix="/api/agent-mode", tags=["agent mode"])


@router.get("")
async def read_agent_mode(
    user: CurrentUserDep, sessions: Sessions, response: Response
) -> AgentModeOut:
    """How far agents may write: `read_only` or `apply_directly`."""
    response.headers["Cache-Control"] = "no-store"
    return AgentModeOut(
        agent_mode=await agent_mode.read_agent_mode(sessions, person_actor(user))
    )


@router.put("")
async def set_agent_mode(
    body: AgentModeIn, user: CurrentUserDep, sessions: Sessions
) -> AgentModeOut:
    """Set the agent mode for Koach and every external agent.

    Waits for an agent write in flight.
    """
    return AgentModeOut(
        agent_mode=await agent_mode.change_agent_mode(
            sessions, person_actor(user), body.agent_mode
        )
    )
