"""API keys for external agents (T21, D15, ACC-2, PLAT-6): browser sessions only.

`CurrentUserDep` refuses any `Authorization` header, so no API key, MCP client
or agent creates, lists or revokes a key, its own included, and no catalog tool
reaches these routes. A key is shown once, in the response that creates it.
"""

from uuid import UUID

from fastapi import APIRouter, Response

from koach.dependencies import CurrentUserDep, Sessions
from koach.dtos.api_keys import (
    ApiKeyIn,
    ApiKeyOut,
    ApiKeysOut,
    ConnectionOut,
    CreatedApiKeyOut,
)
from koach.middleware import request_id
from koach.services import api_keys
from koach.services.auth import CurrentUser
from koach.services.unit_of_work import Actor

router = APIRouter(prefix="/api/api-keys", tags=["API keys"])


def _person(user: CurrentUser) -> Actor:
    return Actor(
        user_id=user.user_id,
        source="person",
        interface="web",
        request_id=request_id.get(),
    )


@router.get("")
async def list_api_keys(
    user: CurrentUserDep, sessions: Sessions, response: Response
) -> ApiKeysOut:
    """The User's keys and OAuth connections, revoked ones too, newest first.

    Never a key or a token.
    """
    response.headers["Cache-Control"] = "no-store"
    listed = await api_keys.list_keys(sessions, _person(user))
    return ApiKeysOut(
        keys=[ApiKeyOut.model_validate(r, from_attributes=True) for r in listed.keys],
        connections=[
            ConnectionOut.model_validate(r, from_attributes=True)
            for r in listed.connections
        ],
    )


@router.post("")
async def create_api_key(
    body: ApiKeyIn, user: CurrentUserDep, sessions: Sessions, response: Response
) -> CreatedApiKeyOut:
    """Create a key, shown in this response only.

    Repeating the create returns the key's row with `key: null`; the same ID
    with another name is 409 `conflict`.
    """
    response.headers["Cache-Control"] = "no-store"
    created = await api_keys.create_key(sessions, _person(user), body.id, body.name)
    out = ApiKeyOut.model_validate(created.row, from_attributes=True)
    return CreatedApiKeyOut(**out.model_dump(), key=created.key)


@router.delete("/{key_id}")
async def revoke_api_key(
    key_id: UUID, user: CurrentUserDep, sessions: Sessions, response: Response
) -> ApiKeyOut:
    """Revoke a key, or disconnect a connection: refused on its next call, and a
    connection's refresh token with it. Revoking again changes nothing."""
    response.headers["Cache-Control"] = "no-store"
    row = await api_keys.revoke_key(sessions, _person(user), key_id)
    return ApiKeyOut.model_validate(row, from_attributes=True)
