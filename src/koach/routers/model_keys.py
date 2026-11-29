"""The signed-in User's model key (T19a, ADR 0007): browser sessions only.

`CurrentUserDep` refuses any `Authorization` header, so no API key, MCP client
or agent reaches these routes, and the service refuses any actor that is not
the person on the web (`PERSON_ONLY`). The key
is accepted once and never returned; reads show its last four characters.
"""

from fastapi import APIRouter, Response

from koach.dependencies import CurrentUserDep, OpenRouter, Sessions, person_actor
from koach.dtos.model_keys import ModelKeyIn, ModelKeyOut
from koach.models.model_keys import ModelKey
from koach.services import model_keys

router = APIRouter(prefix="/api/model-key", tags=["model key"])


def _out(row: ModelKey | None, response: Response) -> ModelKeyOut:
    response.headers["Cache-Control"] = "no-store"
    if row is None:
        return ModelKeyOut(source=None, hint=None, limit_usd=None, limit_reset=None)
    return ModelKeyOut.model_validate(row, from_attributes=True)


@router.get("")
async def get_model_key(
    user: CurrentUserDep, sessions: Sessions, response: Response
) -> ModelKeyOut:
    """The User's key: its source, last four characters and any spend limit."""
    return _out(await model_keys.read(sessions, person_actor(user)), response)


@router.put("")
async def put_model_key(
    body: ModelKeyIn,
    user: CurrentUserDep,
    sessions: Sessions,
    openrouter: OpenRouter,
    response: Response,
) -> ModelKeyOut:
    """Save the User's own OpenRouter key, after OpenRouter accepts it.

    Replaces an own key. Refused with 409 `model_key_provisioned` while the
    User has a key Koach provides.
    """
    row = await model_keys.save_own(sessions, openrouter, person_actor(user), body.key)
    return _out(row, response)


@router.delete("")
async def delete_model_key(
    user: CurrentUserDep, sessions: Sessions, response: Response
) -> ModelKeyOut:
    """Remove the User's own key. Removing it again changes nothing."""
    await model_keys.remove_own(sessions, person_actor(user))
    return _out(None, response)
