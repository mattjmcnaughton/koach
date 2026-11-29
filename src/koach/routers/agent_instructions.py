"""Instructions (T30, TDD 8b): the person reads and writes them in the browser.

Agents read them through the catalog's `read_instructions`. The write is on
`PERSON_ONLY`: `CurrentUserDep` refuses any `Authorization` header, and the
service refuses every actor that is not the person on the web.
"""

from fastapi import APIRouter, Response

from koach.dependencies import CurrentUserDep, Sessions
from koach.dtos.agent_instructions import InstructionsIn, InstructionsOut
from koach.middleware import request_id
from koach.services.agent_instructions import (
    Instructions,
    get_instructions,
    save_instructions,
)
from koach.services.unit_of_work import Actor

router = APIRouter(prefix="/api/agent", tags=["instructions and skills"])


def _out(instructions: Instructions) -> InstructionsOut:
    return InstructionsOut(
        text=instructions.text,
        revision=instructions.revision,
        updated_at=instructions.updated_at,
    )


@router.get("/instructions")
async def read_instructions(
    user: CurrentUserDep, sessions: Sessions, response: Response
) -> InstructionsOut:
    """The person's Instructions: empty at revision 0 until the first save."""
    response.headers["Cache-Control"] = "no-store"
    return _out(await get_instructions(sessions, user.user_id))


@router.put("/instructions")
async def write_instructions(
    body: InstructionsIn, user: CurrentUserDep, sessions: Sessions
) -> InstructionsOut:
    """Replace the Instructions, edited from `expected_revision`.

    Another stored revision is `409 stale_revision`; saving the text already
    saved changes nothing.
    """
    actor = Actor(
        user_id=user.user_id,
        source="person",
        interface="web",
        request_id=request_id.get(),
    )
    return _out(
        await save_instructions(sessions, actor, body.text, body.expected_revision)
    )
