"""Account persistence without transaction ownership."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import select

from koach.models import Account

if TYPE_CHECKING:
    import uuid

    from sqlalchemy.ext.asyncio import AsyncSession

    from koach.auth import AuthIdentity


class AccountRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, account_id: uuid.UUID) -> Account | None:
        return await self.session.get(Account, account_id)

    async def get_by_identity(self, issuer: str, subject: str) -> Account | None:
        return await self.session.scalar(
            select(Account).where(
                Account.auth_issuer == issuer,
                Account.auth_subject == subject,
            )
        )

    async def create(self, identity: AuthIdentity, *, time_zone: str) -> Account:
        account = Account(
            auth_issuer=identity.issuer,
            auth_subject=identity.subject,
            time_zone=time_zone,
        )
        self.session.add(account)
        await self.session.flush()
        return account

    async def update_time_zone(self, account: Account, time_zone: str) -> Account:
        account.time_zone = time_zone
        await self.session.flush()
        return account
