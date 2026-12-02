"""Delete all my data (ACC-7, U8, constitution 6.3).

Permanently removes the User and all their data. First, outside any database
transaction, it releases what the User holds at other services; then one
guarded transaction deletes the User row, and `ON DELETE CASCADE` removes every
row of theirs in every User-data table, the audit log and every Sign-in with
it. Only the person can do it, in the browser: no agent credential can
(constitution 4.1). Doing it again finds no Sign-in, so it changes nothing.
"""

from uuid import UUID

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from koach.models.sign_ins import SignIn
from koach.services import reminders
from koach.services.auth import OIDCProvider
from koach.services.model_keys import revoke_provisioned
from koach.services.profile import require_person_in_browser
from koach.services.unit_of_work import Actor, delete_user, unit_of_work


async def release_account_resources(
    sessions: async_sessionmaker[AsyncSession], user_id: UUID
) -> None:
    """Release what the User holds outside Koach's database, before deleting.

    Revokes the OpenRouter key provisioned for the User (ADR 0007). It runs
    outside any transaction, so no database lock waits on another service. An
    error stops the delete, and the person can delete again, so it must be safe
    to call twice and do nothing for a User who holds nothing.
    """
    await revoke_provisioned(sessions, user_id)


async def delete_all_my_data(
    sessions: async_sessionmaker[AsyncSession],
    provider: OIDCProvider,
    actor: Actor,
    sign_in_id: UUID,
) -> str | None:
    """Delete the actor's User and everything theirs; returns the provider's logout URL.

    The browser goes there next, so the provider's session ends too, as when
    signing out.
    """
    require_person_in_browser(actor)
    await release_account_resources(sessions, actor.user_id)
    async with unit_of_work(actor, sessions) as session:
        id_token = await session.scalar(
            select(SignIn.id_token).where(
                SignIn.id == sign_in_id, SignIn.user_id == actor.user_id
            )
        )
        await delete_user(session, actor.user_id)
    # The reminder tick's schedule no longer holds them (T79).
    reminders.changed()
    try:
        return await provider.end_session_url(id_token)
    except (httpx.HTTPError, ValueError):
        return None
