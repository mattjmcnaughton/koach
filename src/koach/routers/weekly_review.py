"""The weekly review (T77, core refactor plan 3).

Read only, from the browser; agents read the same through the catalog tool
`read_weekly_review`.
"""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query, Response

from koach.dependencies import CurrentUserDep, Sessions
from koach.dtos.weekly_review import WeeklyReviewOut, weekly_review_out
from koach.services import weekly_review

router = APIRouter(prefix="/api", tags=["weekly review"])


@router.get("/weekly-review")
async def read_weekly_review(
    user: CurrentUserDep,
    sessions: Sessions,
    response: Response,
    week: Annotated[
        date | None,
        Query(description="A day of the week to review; this week if left out"),
    ] = None,
) -> WeeklyReviewOut:
    """The week's plan against what was done, goals served and habit hits."""
    response.headers["Cache-Control"] = "no-store"
    return weekly_review_out(
        await weekly_review.read_weekly_review(sessions, user.user_id, week)
    )
