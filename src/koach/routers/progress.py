"""Habit progress and the recent record (T17, TDD 7.1, SEA-11).

Read only, from the browser; agents read the same through the catalog tool
`read_progress`.
"""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query, Response

from koach.dependencies import CurrentUserDep, Sessions
from koach.dtos.progress import ProgressOut, progress_out
from koach.services import progress

router = APIRouter(prefix="/api", tags=["progress"])


@router.get("/progress")
async def read_progress(
    user: CurrentUserDep,
    sessions: Sessions,
    response: Response,
    on: Annotated[date | None, Query(description="A day of the period to show")] = None,
) -> ProgressOut:
    """Each current-season habit's progress and recent record, for `on`'s periods."""
    response.headers["Cache-Control"] = "no-store"
    return progress_out(await progress.read_progress(sessions, user.user_id, on))
