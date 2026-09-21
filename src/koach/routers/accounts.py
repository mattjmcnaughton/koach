"""Authenticated owner account routes."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession  # noqa: TC002

from koach.db import get_session
from koach.dependencies import CurrentAccount
from koach.dtos.auth import AccountDTO, AccountUpdate
from koach.services.accounts import AccountService

router = APIRouter(prefix="/api/v1/account", tags=["account"])


@router.get("", response_model=AccountDTO)
async def get_account(account: CurrentAccount) -> AccountDTO:
    return AccountDTO.model_validate(account)


@router.patch("", response_model=AccountDTO)
async def update_account(
    body: AccountUpdate,
    account: CurrentAccount,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> AccountDTO:
    updated = await AccountService(session).update_time_zone(account, body.time_zone)
    return AccountDTO.model_validate(updated)
