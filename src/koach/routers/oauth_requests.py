"""The consent page's API (T57, R3 TDD 5.4): `PERSON_ONLY`, browser only.

`CurrentUserDep` refuses any `Authorization` header and checks the write's
`Origin` and JSON body, so no agent, key or connection grants access, its own
included (AGT-22). Every request is bound to the browser that started it by
the `koach_oauth` cookie.
"""

from uuid import UUID

from fastapi import APIRouter, Request, Response

from koach.dependencies import CurrentUserDep, Sessions, person_actor
from koach.dtos.oauth import AnsweredOut, ApproveIn, OAuthRequestOut
from koach.routers.oauth import BINDING_COOKIE, no_store
from koach.services import oauth

router = APIRouter(prefix="/api/oauth/requests", tags=["OAuth"])


@router.get("/{request_id}")
async def read_oauth_request(
    request_id: UUID,
    request: Request,
    user: CurrentUserDep,
    sessions: Sessions,
    response: Response,
) -> OAuthRequestOut:
    """A request to connect, for the consent page.

    Bound to another browser is `403 oauth_wrong_browser`; expired is `410
    oauth_expired`.
    """
    no_store(response)
    view = await oauth.read_request(
        sessions, person_actor(user), request_id, request.cookies.get(BINDING_COOKIE)
    )
    return OAuthRequestOut.model_validate(view, from_attributes=True)


@router.post("/{request_id}/approve")
async def approve_oauth_request(
    request_id: UUID,
    body: ApproveIn,
    request: Request,
    user: CurrentUserDep,
    sessions: Sessions,
    response: Response,
) -> AnsweredOut:
    """Connect the app as `name`; the browser then goes to `redirect_to`.

    Answered already is `409 oauth_answered`; the 11th approval in an hour is
    `429 too_many_approvals`; "Koach" as the name is `422`.
    """
    no_store(response)
    redirect_to = await oauth.approve(
        sessions,
        person_actor(user),
        request_id,
        request.cookies.get(BINDING_COOKIE),
        body.name,
    )
    return AnsweredOut(redirect_to=redirect_to)


@router.post("/{request_id}/deny")
async def deny_oauth_request(
    request_id: UUID,
    request: Request,
    user: CurrentUserDep,
    sessions: Sessions,
    response: Response,
) -> AnsweredOut:
    """Cancel: the browser goes back to the app with `error=access_denied`."""
    no_store(response)
    redirect_to = await oauth.deny(
        sessions, person_actor(user), request_id, request.cookies.get(BINDING_COOKIE)
    )
    return AnsweredOut(redirect_to=redirect_to)
