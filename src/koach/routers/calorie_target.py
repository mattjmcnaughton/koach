"""Maintenance calories, the suggested calorie target, and Adopt (T44, ACC-5, ACC-6).

The person's routes, from the browser; agents call the same services through
the catalog tools `read_calorie_target` and `adopt_calorie_target` (ADR 0008).
"""

from fastapi import APIRouter, Response

from koach.dependencies import CurrentUserDep, Sessions
from koach.dtos.calorie_target import (
    AdoptedOut,
    AdoptIn,
    CalorieTargetOut,
    calorie_target_out,
)
from koach.dtos.seasons import TargetOut
from koach.middleware import request_id
from koach.services.auth import CurrentUser
from koach.services.calorie_target import adopt_calorie_target, read_calorie_target
from koach.services.unit_of_work import Actor

router = APIRouter(prefix="/api", tags=["calorie target"])


def _person(user: CurrentUser) -> Actor:
    return Actor(
        user_id=user.user_id,
        source="person",
        interface="web",
        request_id=request_id.get(),
    )


@router.get("/calorie-target")
async def calorie_target(
    user: CurrentUserDep, sessions: Sessions, response: Response
) -> CalorieTargetOut:
    """Today's maintenance calories and suggested target, with each input and step.

    Anything missing is named in `missing`, never guessed.
    """
    response.headers["Cache-Control"] = "no-store"
    return calorie_target_out(await read_calorie_target(sessions, user.user_id))


@router.post("/calorie-target/adopt")
async def adopt(body: AdoptIn, user: CurrentUserDep, sessions: Sessions) -> AdoptedOut:
    """Set a calorie habit's target from today to the suggested target.

    Worked out again on the server. `409 not_a_calorie_habit` for a habit that
    is not a live day calorie habit of the current season;
    `409 calorie_target_unavailable` without a calorie aim or with an input
    missing. Again on the same day sets the same target.
    """
    written, view = await adopt_calorie_target(sessions, _person(user), body.habit_id)
    return AdoptedOut(
        target=TargetOut.model_validate(written),
        calorie_target=calorie_target_out(view),
    )
