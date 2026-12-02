"""The profile: time zone, units, calorie inputs and home city (ACC-3, D8, TDD 5.1).

Changing the time zone moves no entry: entries keep the local date they were
recorded with (constitution 6.1); only "today" follows the new zone. Changing
the units changes how quantities are shown, never what is stored (6.2).

The calorie inputs (birth date, sex, height, activity level and calorie aim,
R2 TDD 5.1) are each absent until set, and can be cleared again.

The home city (R4 TDD 6.2, D42) is a place a search returned: given its ID and
the name searched, the server searches again and stores that result's name,
area and coordinates rounded to 0.01°, so coordinates only ever come from the
provider. Clearing it nulls all five columns.
"""

from collections.abc import Mapping
from typing import Any, Literal
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from koach.domain.dates import local_date
from koach.domain.units import Units
from koach.errors import AppError, InvalidFieldError, NotFoundError
from koach.models.profiles import Profile
from koach.repositories.profiles import ProfileRepository
from koach.services import reminders, seasons, weather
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
    home_place: tuple[int, str] | None | Literal["keep"] = "keep",
) -> Profile:
    """Set the time zone, the units and any calorie input; None keeps a value.

    `calorie_inputs` maps a column (`birth_date`, `sex`, `height_cm`,
    `activity_level`, `calorie_aim`) to its new value, None clearing it. A
    birth date must be before today in the profile's time zone.

    An agent may change them too, as the agent mode allows (ADR 0008); Delete
    all my data stays the person's alone. A value equal to the stored one
    writes nothing, so repeating a change adds no audit row; of two different
    changes, the later one wins.

    `home_place` is `(id, name)` from a search, None to clear it, or "keep".
    The place is looked up before this call's own transaction opens; a name
    whose search lacks the ID is `place_not_found`, and the provider down is
    `weather_unavailable`. Inside an offer's dry run or apply, the caller's
    transaction is already open, so a failure there refuses that write.
    """
    place = (
        None
        if home_place is None or home_place == "keep"
        else await weather.find_place(*home_place)
    )
    async with unit_of_work(actor, sessions) as session:
        profile = _found(await ProfileRepository(session, actor.user_id).current())
        moved = time_zone is not None and time_zone != profile.time_zone
        if moved:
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
        if home_place != "keep" and place != profile.home_place:
            profile.home_place = place
    if moved:
        # Reminder times follow the new zone (T79).
        reminders.changed()
    return profile
