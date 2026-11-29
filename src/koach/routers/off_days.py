"""Off days (T42, PLAN-1, PLAN-8 to PLAN-10): the person's, from the browser.

Agents reach the same services through the tool catalog
(services/tools/off_days.py). Setting an off day on a date with plans is the
preview, then the set with its basis (TDD R2 5.7).
"""

from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, Query, Response
from fastapi.exceptions import RequestValidationError

from koach.dependencies import CurrentUserDep, Sessions
from koach.dtos.off_days import OffDayIn, OffDayOut, OffDayPreviewOut, OffDaysOut
from koach.middleware import request_id
from koach.models.off_days import OffDay
from koach.services import off_days
from koach.services.auth import CurrentUser
from koach.services.unit_of_work import Actor

router = APIRouter(prefix="/api", tags=["off days"])

# The longest span one read returns, as plan items'.
_MAX_SPAN = timedelta(days=366)


def _person(user: CurrentUser) -> Actor:
    return Actor(
        user_id=user.user_id,
        source="person",
        interface="web",
        request_id=request_id.get(),
    )


def off_day_out(row: OffDay) -> OffDayOut:
    return OffDayOut(on_date=row.on_date, set_at=row.created_at)


@router.get("/off-days")
async def read_off_days(
    user: CurrentUserDep,
    sessions: Sessions,
    response: Response,
    start: Annotated[date, Query(alias="from")],
    end: Annotated[date, Query(alias="to")],
) -> OffDaysOut:
    """The User's off days dated `from` to `to` inclusive."""
    if end < start or end - start > _MAX_SPAN:
        raise RequestValidationError(
            [{"loc": ("query", "to"), "msg": "on or after from, at most a year later"}]
        )
    response.headers["Cache-Control"] = "no-store"
    found = await off_days.read_off_days(sessions, user.user_id, start, end)
    return OffDaysOut(off_days=[off_day_out(o) for o in found])


@router.get("/off-days/{on_date}/preview")
async def preview_off_day(
    on_date: date, user: CurrentUserDep, sessions: Sessions, response: Response
) -> OffDayPreviewOut:
    """What making the date an off day would remove: its unrecorded plan items."""
    response.headers["Cache-Control"] = "no-store"
    found = await off_days.preview_off_day(sessions, user.user_id, on_date)
    return OffDayPreviewOut(
        on_date=found.on_date,
        off_day=None if found.off_day is None else off_day_out(found.off_day),
        lines=list(found.removes.lines),
        count=found.removes.count,
        basis=list(found.removes.basis),
    )


@router.put("/off-days/{on_date}")
async def set_off_day(
    on_date: date, body: OffDayIn, user: CurrentUserDep, sessions: Sessions
) -> OffDayOut:
    """Make the date an off day, removing the plan items its preview listed."""
    off_day, _ = await off_days.set_off_day(
        sessions, _person(user), on_date, remove_plan_item_ids=body.remove_plan_item_ids
    )
    return off_day_out(off_day)


@router.delete("/off-days/{on_date}", status_code=204)
async def clear_off_day(
    on_date: date, user: CurrentUserDep, sessions: Sessions
) -> None:
    """Clear the off day; clearing again changes nothing, and nothing comes back."""
    await off_days.clear_off_day(sessions, _person(user), on_date)
