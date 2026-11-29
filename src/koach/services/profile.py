"""The profile: time zone, units and the calorie inputs (ACC-3, D8, TDD 5.1).

Changing the time zone moves no entry: entries keep the local date they were
recorded with (constitution 6.1); only "today" follows the new zone. Changing
the units changes how quantities are shown, never what is stored (6.2).

The calorie inputs (birth date, sex, height, activity level and calorie aim,
R2 TDD 5.1) are each absent until set, and can be cleared again.
"""

from collections.abc import Mapping
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from koach.domain.dates import local_date
from koach.errors import AppError, InvalidFieldError, NotFoundError
from koach.models.profiles import Profile, Units
from koach.repositories.profiles import ProfileRepository
from koach.services import seasons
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


def require_person_or_offer(actor: Actor) -> None:
    """The person in the browser, or an agent's offer being applied or dry-run.

    `offer_id` is set only by applying an offer and by drafting's rolled-back
    dry run, so an agent changes text later Turns follow, its Instructions and
    skills, only through the person's Apply (TDD R2 6.6, D31).
    """
    if actor.source == "agent" and actor.offer_id is not None:
        return
    require_person_in_browser(actor)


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
    calorie_inputs: Mapping[str, Any] | None = None,
) -> Profile:
    """Set the time zone, the units and any calorie input; None keeps a value.

    `calorie_inputs` maps a column (`birth_date`, `sex`, `height_cm`,
    `activity_level`, `calorie_aim`) to its new value, None clearing it. A
    birth date must be before today in the profile's time zone.

    An agent may change them too, as the agent mode allows (ADR 0008); Delete
    all my data stays the person's alone. A value equal to the stored one
    writes nothing, so repeating a change adds no audit row; of two different
    changes, the later one wins.
    """
    async with unit_of_work(actor, sessions) as session:
        profile = _found(await ProfileRepository(session, actor.user_id).current())
        if time_zone is not None and time_zone != profile.time_zone:
            profile.time_zone = time_zone
        if units is not None and units != profile.units:
            profile.units = units
        for column, value in (calorie_inputs or {}).items():
            if (
                column == "birth_date"
                and value is not None
                and value >= local_date(seasons.now(), profile.time_zone)
            ):
                raise InvalidFieldError("birth_date", "before today")
            if value != getattr(profile, column):
                setattr(profile, column, value)
    return profile
