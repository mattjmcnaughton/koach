"""Owner account commands."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

    from koach.models import Account

from koach.repositories.accounts import AccountRepository


class AccountService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.accounts = AccountRepository(session)

    async def update_time_zone(self, account: Account, time_zone: str) -> Account:
        try:
            updated = await self.accounts.update_time_zone(account, time_zone)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise
        return updated
