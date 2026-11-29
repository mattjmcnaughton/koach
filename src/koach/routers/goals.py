"""Goal values and goal status (T18, TDD 5.2, 7.2, SEA-2c to SEA-2g).

The person's routes, from the browser; agents call the same services through
the tool catalog with their own credential, so every write here has the person
as its source (constitution 1.4).
"""

from uuid import UUID

from fastapi import APIRouter, Response, status

from koach.dependencies import CurrentUserDep, Sessions
from koach.dtos.goals import (
    GoalStatusesOut,
    GoalValueEdit,
    GoalValueIn,
    GoalValueOut,
    GoalValuesOut,
    statuses_out,
)
from koach.middleware import request_id
from koach.services import goals
from koach.services.auth import CurrentUser
from koach.services.unit_of_work import Actor

router = APIRouter(prefix="/api", tags=["goals"])


def _person(user: CurrentUser) -> Actor:
    return Actor(
        user_id=user.user_id,
        source="person",
        interface="web",
        request_id=request_id.get(),
    )


@router.get("/goal-status")
async def read_goal_status(
    user: CurrentUserDep, sessions: Sessions, response: Response
) -> GoalStatusesOut:
    """Each current-season goal's status as of today, with a keep goal's weeks."""
    response.headers["Cache-Control"] = "no-store"
    return statuses_out(await goals.read_goal_status(sessions, user.user_id))


@router.get("/goals/{goal_id}/values")
async def list_goal_values(
    goal_id: UUID, user: CurrentUserDep, sessions: Sessions, response: Response
) -> GoalValuesOut:
    """A goal's values, newest first."""
    response.headers["Cache-Control"] = "no-store"
    found = await goals.list_goal_values(sessions, user.user_id, goal_id)
    return GoalValuesOut(values=[GoalValueOut.model_validate(v) for v in found])


@router.post("/goal-values")
async def record_goal_value(
    body: GoalValueIn, user: CurrentUserDep, sessions: Sessions
) -> GoalValueOut:
    """Record a goal's value for a date; a date that has one is replaced."""
    recorded = await goals.record_goal_value(
        sessions,
        _person(user),
        value_id=body.id,
        goal_id=body.goal_id,
        on_date=body.on_date,
        value=body.value,
    )
    return GoalValueOut.model_validate(recorded)


@router.patch("/goal-values/{value_id}")
async def edit_goal_value(
    value_id: UUID, body: GoalValueEdit, user: CurrentUserDep, sessions: Sessions
) -> GoalValueOut:
    """Set a goal value's date or number."""
    edited = await goals.edit_goal_value(
        sessions, _person(user), value_id, body.model_dump(exclude_unset=True)
    )
    return GoalValueOut.model_validate(edited)


@router.delete("/goal-values/{value_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_goal_value(
    value_id: UUID, user: CurrentUserDep, sessions: Sessions
) -> None:
    """Delete a goal value; deleting again changes nothing."""
    await goals.delete_goal_value(sessions, _person(user), value_id)
