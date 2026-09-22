"""OIDC login, callback, logout, and session routes."""

from __future__ import annotations

from typing import Annotated

from authlib.integrations.base_client.errors import OAuthError
from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession  # noqa: TC002

from koach.auth import fetch_identity, oauth
from koach.config import settings
from koach.db import get_session
from koach.dependencies import get_optional_current_account, require_same_origin
from koach.dtos.auth import AccountDTO, SessionDTO
from koach.services.auth import AuthService, OwnerAccessDeniedError

router = APIRouter(tags=["auth"])


@router.get("/auth/login")
async def login(request: Request) -> Response:
    client = oauth.create_client(settings.oidc_provider)
    if client is None:
        raise RuntimeError("configured auth provider is unavailable")
    return await client.authorize_redirect(request, settings.oidc_callback_url)


@router.get("/auth/callback")
async def auth_callback(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> Response:
    try:
        client = oauth.create_client(settings.oidc_provider)
        if client is None:
            raise RuntimeError("configured auth provider is unavailable")
        token = await client.authorize_access_token(request)
        account = await AuthService(session).sign_in(fetch_identity(token))
    except OwnerAccessDeniedError:
        request.session.clear()
        return RedirectResponse("/login?error=access_denied", status_code=303)
    except (OAuthError, ValueError):
        request.session.clear()
        return RedirectResponse("/login?error=auth_failed", status_code=303)

    request.session.clear()
    request.session["account_id"] = str(account.id)
    return RedirectResponse("/", status_code=303)


@router.post("/auth/logout", status_code=204)
async def logout(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> Response:
    if await get_optional_current_account(request, session) is not None:
        require_same_origin(request)
    request.session.clear()
    response = Response(status_code=204)
    response.delete_cookie("session", path="/")
    return response


@router.get("/api/v1/auth/session", response_model=SessionDTO)
async def auth_session(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> SessionDTO:
    account = await get_optional_current_account(request, session)
    if account is None:
        return SessionDTO(authenticated=False)
    return SessionDTO(authenticated=True, account=AccountDTO.model_validate(account))
