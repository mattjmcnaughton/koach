"""Authenticated owner account dependencies."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession  # noqa: TC002

from koach.config import settings
from koach.db import get_session
from koach.models import Account  # noqa: TC001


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

    account = await session.get(Account, account_id)
    if account is None or (
        account.auth_issuer != settings.owner_oidc_issuer
        or account.auth_subject != settings.owner_oidc_subject
    ):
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
    return account


CurrentAccount = Annotated[Account, Depends(get_current_account)]
