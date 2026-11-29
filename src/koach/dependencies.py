"""Request dependencies: the signed-in User, checked on every request (ADR 0001).

`CurrentUserDep` loads the User from the Sign-in cookie, checks the address is
still on the allowlist, and renews the cookie for another 90 days. It refuses
any `Authorization` header, so no API key reaches these routes. For a write
it first checks cross-site protection: the `Origin` must be Koach's own, and a
body must be JSON, which other sites cannot send without a CORS preflight that
Koach refuses (C8).
"""

from typing import Annotated

from fastapi import Depends, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from koach import db
from koach.config import settings
from koach.errors import AppError
from koach.services.auth import (
    SIGN_IN_LIFETIME,
    CurrentUser,
    OIDCProvider,
    authenticate,
)
from koach.services.openrouter import OpenRouterKeys
from koach.services.unit_of_work import Actor

SIGN_IN_COOKIE = "koach_sign_in"
_SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


class NotSignedInError(AppError):
    status_code = 401
    code = "not_signed_in"

    def __init__(self) -> None:
        super().__init__("Sign in to Koach to continue.")


class BrowserSessionRequiredError(AppError):
    """Routes behind a Sign-in refuse any `Authorization` header (TDD 6).

    API keys work only at `/mcp` (D15), so nothing here takes one.
    """

    status_code = 403
    code = "browser_session_required"

    def __init__(self) -> None:
        super().__init__("Sign in to Koach in the browser for this.")


class ForeignOriginError(AppError):
    status_code = 403
    code = "foreign_origin"

    def __init__(self) -> None:
        super().__init__("This request did not come from Koach.")


class NotJSONError(AppError):
    status_code = 415
    code = "unsupported_media_type"

    def __init__(self) -> None:
        super().__init__("Send the request body as application/json.")


def person_actor(user: CurrentUser) -> Actor:
    """The signed-in person on the web: the actor every browser route acts as."""
    from koach.middleware import request_id

    return Actor(
        user_id=user.user_id,
        source="person",
        interface="web",
        request_id=request_id.get(),
    )


def get_sessions() -> async_sessionmaker[AsyncSession]:
    """The sessionmaker services use; tests point it at their own database."""
    return db.async_session


def get_provider() -> OIDCProvider:
    return OIDCProvider(settings)


def get_openrouter() -> OpenRouterKeys:
    """OpenRouter's key API; tests replace it with a fake."""
    return OpenRouterKeys()


Sessions = Annotated[async_sessionmaker[AsyncSession], Depends(get_sessions)]
Provider = Annotated[OIDCProvider, Depends(get_provider)]
OpenRouter = Annotated[OpenRouterKeys, Depends(get_openrouter)]


def set_sign_in_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        SIGN_IN_COOKIE,
        token,
        max_age=int(SIGN_IN_LIFETIME.total_seconds()),
        httponly=True,
        # Secure everywhere but a plain-http development origin.
        secure=settings.public_origin.startswith("https://"),
        samesite="lax",
        path="/",
    )


def clear_sign_in_cookie(response: Response) -> None:
    response.delete_cookie(
        SIGN_IN_COOKIE,
        httponly=True,
        secure=settings.public_origin.startswith("https://"),
        samesite="lax",
        path="/",
    )


def check_write(request: Request) -> None:
    """Refuse a cross-site write: a foreign `Origin` is 403, a non-JSON body 415."""
    if request.method in _SAFE_METHODS:
        return
    if request.headers.get("origin") != settings.public_origin.rstrip("/"):
        raise ForeignOriginError()
    has_body = request.headers.get("content-length", "0") != "0" or (
        "transfer-encoding" in request.headers
    )
    content_type = request.headers.get("content-type", "")
    media_type = content_type.split(";", 1)[0].strip().lower()
    if (has_body or content_type) and media_type != "application/json":
        raise NotJSONError()


async def current_user(
    request: Request, response: Response, sessions: Sessions
) -> CurrentUser:
    if "authorization" in request.headers:
        raise BrowserSessionRequiredError()
    check_write(request)
    token = request.cookies.get(SIGN_IN_COOKIE)
    user = await authenticate(sessions, settings, token) if token else None
    if user is None:
        raise NotSignedInError()
    assert token is not None
    set_sign_in_cookie(response, token)
    return user


CurrentUserDep = Annotated[CurrentUser, Depends(current_user)]
