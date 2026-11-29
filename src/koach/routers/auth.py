"""Sign in, sign out and the signed-in User (ADR 0001, T04).

The callback is a browser navigation, so a refusal sends the browser to the
sign-in page with a `refused` code the page turns into its message. A refused
start answers with the error envelope, whose code the page shows the same way.
No response carries a provider token.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import RedirectResponse

from koach.dependencies import (
    SIGN_IN_COOKIE,
    CurrentUserDep,
    OpenRouter,
    Provider,
    Sessions,
    check_write,
    clear_sign_in_cookie,
    person_actor,
    set_sign_in_cookie,
)
from koach.dtos.auth import (
    MeOut,
    SignedOut,
    SignInStartIn,
    SignInStartOut,
)
from koach.dtos.profile import profile_out
from koach.services.auth import (
    START_LIFETIME,
    SignInRefusedError,
    begin_sign_in,
    end_sign_in,
    finish_sign_in,
    profile_of,
    sign_out,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])

# Holds the browser binding for a sign-in in progress.
START_COOKIE = "koach_sign_in_start"


def _no_store(response: Response) -> Response:
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


def _refused(code: str) -> Response:
    return _no_store(RedirectResponse(f"/sign-in?refused={code}", status_code=303))


@router.post("/start")
async def start(
    body: SignInStartIn,
    sessions: Sessions,
    provider: Provider,
    response: Response,
    _: Annotated[None, Depends(check_write)],
) -> SignInStartOut:
    """Start signing in; the page then sends the browser to `url`.

    A POST, because it stores the sign-in state: reads never change anything
    (ADR 0001). `switch` asks the provider to choose the account again.
    `return_to` is a consent page, `/connect/{uuid}`, to land on afterwards;
    anything else lands on Today.
    """
    binding, url = await begin_sign_in(
        sessions,
        provider,
        time_zone=body.time_zone,
        language=body.language,
        prompt_login=body.switch,
        return_to=body.return_to,
    )
    _no_store(response)
    response.set_cookie(
        START_COOKIE,
        binding,
        max_age=int(START_LIFETIME.total_seconds()),
        httponly=True,
        secure=provider.config.public_origin.startswith("https://"),
        samesite="lax",
        path="/api/auth",
    )
    return SignInStartOut(url=url)


@router.get("/callback", include_in_schema=False)
async def callback(
    request: Request, sessions: Sessions, provider: Provider, openrouter: OpenRouter
) -> Response:
    query = request.query_params
    # Keep the code and state out of anything that logs the query string.
    request.scope["query_string"] = b""
    try:
        token, return_to = await finish_sign_in(
            sessions,
            provider,
            openrouter,
            state=query.get("state"),
            binding=request.cookies.get(START_COOKIE),
            code=None if query.get("error") else query.get("code"),
        )
    except SignInRefusedError as refused:
        response = _refused(refused.code)
    else:
        if previous := request.cookies.get(SIGN_IN_COOKIE):
            await end_sign_in(sessions, previous)
        response = _no_store(RedirectResponse(return_to or "/today", status_code=303))
        set_sign_in_cookie(response, token)
    response.delete_cookie(START_COOKIE, path="/api/auth")
    return response


@router.get("/me")
async def me(user: CurrentUserDep, sessions: Sessions, response: Response) -> MeOut:
    """The signed-in User and their profile."""
    _no_store(response)
    profile = await profile_of(sessions, person_actor(user))
    return MeOut(
        user_id=user.user_id,
        email=user.email,
        profile=profile_out(profile) if profile else None,
    )


@router.post("/sign-out")
async def sign_out_here(
    user: CurrentUserDep, sessions: Sessions, provider: Provider, response: Response
) -> SignedOut:
    """End this Sign-in. Then send the browser to `logout_url`."""
    logout_url = await sign_out(sessions, provider, person_actor(user), user.sign_in_id)
    clear_sign_in_cookie(response)
    return SignedOut(logout_url=logout_url)


@router.post("/sign-out-everywhere")
async def sign_out_everywhere(
    user: CurrentUserDep, sessions: Sessions, provider: Provider, response: Response
) -> SignedOut:
    """End every Sign-in of this User. Then send the browser to `logout_url`."""
    logout_url = await sign_out(
        sessions, provider, person_actor(user), user.sign_in_id, everywhere=True
    )
    clear_sign_in_cookie(response)
    return SignedOut(logout_url=logout_url)
