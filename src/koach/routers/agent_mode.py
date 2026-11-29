"""The agent mode (T19, D20): read it, and let the person change it.

Browser only: `CurrentUserDep` refuses any `Authorization` header, and the
service refuses any actor that is not the person on the web, so no agent can
change the mode (constitution 4.1).
"""

from fastapi import APIRouter, Response

from koach.dependencies import CurrentUserDep, Sessions
from koach.dtos.stream import AgentModeIn, AgentModeOut
from koach.middleware import request_id
from koach.services.agent_mode import change_agent_mode
from koach.services.profile import get_profile
from koach.services.unit_of_work import Actor

router = APIRouter(prefix="/api/agent-mode", tags=["agent mode"])


@router.get("")
async def read_agent_mode(
    user: CurrentUserDep, sessions: Sessions, response: Response
) -> AgentModeOut:
    """How far agents may write: `read_only` or `apply_directly`."""
    response.headers["Cache-Control"] = "no-store"
    profile = await get_profile(sessions, user.user_id)
    return AgentModeOut(agent_mode=profile.agent_mode)


@router.put("")
async def set_agent_mode(
    body: AgentModeIn, user: CurrentUserDep, sessions: Sessions
) -> AgentModeOut:
    """Set the agent mode for Koach and every external agent.

    Waits for an agent write in flight.
    """
    actor = Actor(
        user_id=user.user_id,
        source="person",
        interface="web",
        request_id=request_id.get(),
    )
    return AgentModeOut(
        agent_mode=await change_agent_mode(sessions, actor, body.agent_mode)
    )
