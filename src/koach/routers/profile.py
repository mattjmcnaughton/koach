"""The profile: time zone, units and calorie inputs, and Delete all my data (T10, T44).

Every route here is browser only: `CurrentUserDep` refuses any
`Authorization` header (TDD 6). Agents change the profile through the catalog
tool `edit_profile` (ADR 0008); Delete all my data's service refuses any actor
that is not the person on the web.
"""

from fastapi import APIRouter, Response

from koach.dependencies import CurrentUserDep, Provider, Sessions, clear_sign_in_cookie
from koach.dtos.auth import ProfileOut, SignedOut
from koach.dtos.profile import ProfileIn, profile_out
from koach.middleware import request_id
from koach.services.auth import CurrentUser
from koach.services.delete_user import delete_all_my_data
from koach.services.profile import get_profile, update_profile
from koach.services.unit_of_work import Actor

router = APIRouter(prefix="/api", tags=["profile"])


def _person(user: CurrentUser) -> Actor:
    return Actor(
        user_id=user.user_id,
        source="person",
        interface="web",
        request_id=request_id.get(),
    )


@router.get("/profile")
async def read_profile(
    user: CurrentUserDep, sessions: Sessions, response: Response
) -> ProfileOut:
    """The signed-in User's time zone, units, agent mode, calorie inputs, home city."""
    response.headers["Cache-Control"] = "no-store"
    return profile_out(await get_profile(sessions, user.user_id))


@router.patch("/profile")
async def change_profile(
    body: ProfileIn, user: CurrentUserDep, sessions: Sessions
) -> ProfileOut:
    """Change the time zone, the units, a calorie input or the home city.

    A field left out keeps its value; null clears a calorie input or the home
    city. A height is given in cm or in inches (5 ft 11 in is 71 in) and kept
    in cm exactly. The home city is `{id, name}` of a `GET /api/places` result;
    the server searches `name` again and keeps that result's coordinates,
    rounded to 0.01°. No entry's date moves.
    """
    profile = await update_profile(
        sessions,
        _person(user),
        time_zone=body.time_zone,
        units=body.units,
        calorie_inputs=body.calorie_changes(),
        home_place=body.home_place_change(),
    )
    return profile_out(profile)


@router.post("/delete-all-my-data")
async def delete_everything(
    user: CurrentUserDep, sessions: Sessions, provider: Provider, response: Response
) -> SignedOut:
    """Permanently remove the User and all their data; every Sign-in ends.

    Then send the browser to `logout_url`, as when signing out.
    """
    logout_url = await delete_all_my_data(
        sessions, provider, _person(user), user.sign_in_id
    )
    clear_sign_in_cookie(response)
    response.headers["Cache-Control"] = "no-store"
    return SignedOut(logout_url=logout_url)
