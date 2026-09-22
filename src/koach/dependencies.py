"""Authenticated owner account dependencies."""

from __future__ import annotations

from typing import Annotated
from urllib.parse import urlsplit
from uuid import UUID

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession  # noqa: TC002

from koach.config import settings
from koach.db import get_session
from koach.models import Account  # noqa: TC001
from koach.services.auth import AuthService


async def get_optional_current_account(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> Account | None:
    raw_account_id = request.session.get("account_id")
    if not raw_account_id:
        return None
    try:
        account_id = UUID(str(raw_account_id))
    except ValueError:
        request.session.clear()
        return None

    account = await AuthService(session).resolve_owner(account_id)
    if account is None:
        request.session.clear()
        return None
    return account


async def get_current_account(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> Account:
    account = await get_optional_current_account(request, session)
    if account is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="authentication required",
        )
    require_same_origin(request)
    return account


def require_same_origin(request: Request) -> None:
    """Reject unsafe authenticated requests not sent by Koach's browser origin."""
    if request.method in {"GET", "HEAD", "OPTIONS", "TRACE"}:
        return
    if _origin(request.headers.get("origin")) != _callback_origin():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="same-origin request required",
        )


def _callback_origin() -> tuple[str, str, int]:
    parsed = urlsplit(settings.oidc_callback_url)
    return _origin_parts(parsed.scheme, parsed.hostname, parsed.port)


def _origin(value: str | None) -> tuple[str, str, int] | None:
    if (
        value is None
        or value != value.strip()
        or value == "null"
        or "?" in value
        or "#" in value
    ):
        return None
    try:
        parsed = urlsplit(value)
        if (
            parsed.path
            or parsed.query
            or parsed.fragment
            or parsed.username is not None
            or parsed.password is not None
        ):
            return None
        return _origin_parts(parsed.scheme, parsed.hostname, parsed.port)
    except ValueError:
        return None


def _origin_parts(
    scheme: str, hostname: str | None, port: int | None
) -> tuple[str, str, int]:
    normalized_scheme = scheme.lower()
    if normalized_scheme not in {"http", "https"} or hostname is None:
        raise ValueError("invalid browser origin")
    effective_port = port or (443 if normalized_scheme == "https" else 80)
    return normalized_scheme, hostname.lower(), effective_port


CurrentAccount = Annotated[Account, Depends(get_current_account)]
