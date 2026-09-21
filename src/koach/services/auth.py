"""Owner-only account provisioning."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy.exc import IntegrityError

from koach.config import settings
from koach.repositories.accounts import AccountRepository

if TYPE_CHECKING:
    from uuid import UUID

    from sqlalchemy.ext.asyncio import AsyncSession

    from koach.auth import AuthIdentity
    from koach.models import Account


class OwnerAccessDeniedError(ValueError):
    """A valid provider identity is not the configured Koach owner."""


def is_owner_identity(issuer: str, subject: str) -> bool:
    """Return whether an identity is the configured exact owner."""
    return (
        issuer == settings.owner_oidc_issuer and subject == settings.owner_oidc_subject
    )


class AuthService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.accounts = AccountRepository(session)

    async def sign_in(self, identity: AuthIdentity) -> Account:
        if not is_owner_identity(identity.issuer, identity.subject):
            raise OwnerAccessDeniedError("identity is not allowed")

        account = await self.accounts.get_by_identity(identity.issuer, identity.subject)
        if account is not None:
            return account

        try:
            account = await self.accounts.create(identity, time_zone="UTC")
            await self.session.commit()
            return account
        except IntegrityError:
            await self.session.rollback()
            account = await self.accounts.get_by_identity(
                identity.issuer, identity.subject
            )
            if account is None:
                raise
            return account

    async def resolve_owner(self, account_id: UUID) -> Account | None:
        account = await self.accounts.get(account_id)
        if account is None or not is_owner_identity(
            account.auth_issuer, account.auth_subject
        ):
            return None
        return account
