"""The profile's time zone and units (ACC-3 in part, D8, TDD 5.1).

Changing the time zone moves no entry: entries keep the local date they were
recorded with (constitution 6.1); only "today" follows the new zone. Changing
the units changes how quantities are shown, never what is stored (6.2).
"""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from koach.errors import AppError, NotFoundError
from koach.models.profiles import Profile, Units
from koach.repositories.profiles import ProfileRepository
from koach.services.unit_of_work import Actor, unit_of_work


class BrowserOnlyError(AppError):
    """Only the person, in the browser, may do this; no agent credential can (4.1)."""

    status_code = 403
    code = "browser_only"

    def __init__(self) -> None:
        super().__init__("Only you can do this, in Koach in the browser.")


def require_person_in_browser(actor: Actor) -> None:
    if actor.source != "person" or actor.interface != "web":
        raise BrowserOnlyError()


def _found(profile: Profile | None) -> Profile:
    if profile is None:
        # Every sign-in creates one, so this is a User created outside it.
        raise NotFoundError("This account has no profile yet. Sign in again.")
    return profile


async def get_profile(
    sessions: async_sessionmaker[AsyncSession], user_id: UUID
) -> Profile:
    async with sessions() as session:
        return _found(await ProfileRepository(session, user_id).current())


async def update_profile(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    *,
    time_zone: str | None = None,
    units: Units | None = None,
) -> Profile:
    """Set the time zone, the units or both; None keeps a value.

    The person's own change only: an agent's change to the profile is an
    offer, never a direct write (constitution 4.1), so an agent credential is
    refused. A value equal to the stored one writes nothing, so repeating a
    change adds no audit row; of two different changes, the later one wins.
    """
    require_person_in_browser(actor)
    async with unit_of_work(actor, sessions) as session:
        profile = _found(await ProfileRepository(session, actor.user_id).current())
        if time_zone is not None:
            profile.time_zone = time_zone
        if units is not None:
            profile.units = units
    return profile
