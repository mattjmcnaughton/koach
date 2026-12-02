"""Chart series (T87, plan 4.6).

Read only, from the browser; agents read the same through the catalog tool
`read_series`.
"""

from typing import Annotated

from fastapi import APIRouter, Query, Response

from koach.dependencies import CurrentUserDep, Sessions
from koach.dtos.series import GoalSeriesOut, SeriesOut, SeriesQueryIn, series_out
from koach.middleware import request_id
from koach.services import series
from koach.services.unit_of_work import Actor

router = APIRouter(prefix="/api", tags=["series"])


@router.get("/series")
async def read_series(
    user: CurrentUserDep,
    sessions: Sessions,
    response: Response,
    query: Annotated[SeriesQueryIn, Query()],
) -> SeriesOut:
    """A time series from the log: a goal's reading, an exercise, run pace, body
    weight, a nutrient, a habit's hits and streak, or sessions a week."""
    response.headers["Cache-Control"] = "no-store"
    return series_out(await series.read_series(sessions, user.user_id, query.query()))


@router.get("/goal-series")
async def read_goal_series(
    user: CurrentUserDep, sessions: Sessions, response: Response
) -> GoalSeriesOut:
    """Every current-season goal's series, one read for Season's goal cards."""
    response.headers["Cache-Control"] = "no-store"
    actor = Actor(
        user_id=user.user_id,
        source="person",
        interface="web",
        request_id=request_id.get(),
    )
    found = await series.read_goal_series(sessions, actor)
    return GoalSeriesOut(series=[series_out(s) for s in found])
