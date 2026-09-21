"""Owner account commands."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from koach.models import Account


class AccountService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def update_time_zone(self, account: Account, time_zone: str) -> Account:
        account.time_zone = time_zone
        await self.session.commit()
        return account
