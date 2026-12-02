"""Plan items and their outcomes (T15): the person's, from the browser.

Agents reach the same services through the tool catalog
(services/tools/plans.py). One-tap Done on a planned workout is
`POST /api/training-sessions` with `fulfils` (routers/training.py); Done on
planned rest, and every other outcome, is `PUT .../outcome`.
"""

from datetime import date, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Response
from fastapi.exceptions import RequestValidationError

from koach.dependencies import CurrentUserDep, Sessions
from koach.dtos.plans import (
    OutcomeIn,
    OutcomeOut,
    PlanItemOut,
    PlanItemsOut,
    PlannedRestIn,
    PlannedWorkoutEdit,
    PlannedWorkoutIn,
    PlannedWorkoutOut,
    ProgramMarkOut,
)
from koach.dtos.templates import WorkoutExerciseOut
from koach.middleware import request_id
from koach.routers.templates import exercises_in, set_target_out
from koach.services import plans
from koach.services.auth import CurrentUser
from koach.services.unit_of_work import Actor

router = APIRouter(prefix="/api", tags=["plans"])

# The longest span one read returns: a year, as Earlier pages a week at a time.
_MAX_SPAN = timedelta(days=366)


def _person(user: CurrentUser) -> Actor:
    return Actor(
        user_id=user.user_id,
        source="person",
        interface="web",
        request_id=request_id.get(),
    )


def plan_item_out(found: plans.Plan) -> PlanItemOut:
    item, workout, outcome = found.item, found.workout, found.outcome
    return PlanItemOut(
        id=item.id,
        kind=item.kind,
        local_date=item.local_date,
        local_time=item.local_time,
        created_at=item.created_at,
        workout=None
        if workout is None
        else PlannedWorkoutOut(
            name=workout.name,
            activity_type=workout.activity_type,
            template_id=workout.template_id,
            focus_goal_id=found.goals.focus_goal_id,
            goal_ids=list(found.goals.goal_ids),
            program=None
            if found.program is None
            else ProgramMarkOut(
                program_run_id=found.program.run_id,
                program_id=found.program.program_id,
                name=found.program.name,
                week=found.program.week,
            ),
            exercises=[
                WorkoutExerciseOut(
                    exercise_id=e.row.exercise_id,
                    sets=[set_target_out(s, found.loads) for s in e.sets],
                )
                for e in found.exercises
            ],
        ),
        outcome=None
        if outcome is None
        else OutcomeOut(
            outcome=outcome.outcome,
            reason=outcome.reason,
            entry_id=outcome.entry_id,
            entry_local_date=None if found.entry is None else found.entry.local_date,
            source=outcome.source,
            agent_id=outcome.agent_id,
            recorded_at=outcome.created_at,
        ),
    )


@router.get("/plan-items")
async def read_plan_items(
    user: CurrentUserDep,
    sessions: Sessions,
    response: Response,
    start: Annotated[date, Query(alias="from")],
    end: Annotated[date, Query(alias="to")],
) -> PlanItemsOut:
    """The User's plan items dated `from` to `to` inclusive, each with its outcome."""
    if end < start or end - start > _MAX_SPAN:
        raise RequestValidationError(
            [{"loc": ("query", "to"), "msg": "on or after from, at most a year later"}]
        )
    response.headers["Cache-Control"] = "no-store"
    found = await plans.list_plan_items(sessions, user.user_id, start, end)
    return PlanItemsOut(plan_items=[plan_item_out(p) for p in found])


@router.get("/plan-items/{plan_item_id}")
async def read_plan_item(
    plan_item_id: UUID, user: CurrentUserDep, sessions: Sessions, response: Response
) -> PlanItemOut:
    response.headers["Cache-Control"] = "no-store"
    return plan_item_out(
        await plans.get_plan_item(sessions, user.user_id, plan_item_id)
    )


@router.post("/planned-workouts")
async def plan_workout(
    body: PlannedWorkoutIn, user: CurrentUserDep, sessions: Sessions
) -> PlanItemOut:
    """Plan a workout on a date, from a template or as given (PLAN-1)."""
    return plan_item_out(
        await plans.plan_workout(
            sessions,
            _person(user),
            plan_item_id=body.id,
            local_date=body.local_date,
            local_time=body.local_time,
            template_id=body.template_id,
            name=body.name,
            activity_type=body.activity_type,
            exercises=None if body.exercises is None else exercises_in(body.exercises),
            focus_goal_id=body.focus_goal_id,
            goal_ids=body.goal_ids,
        )
    )


@router.patch("/planned-workouts/{plan_item_id}")
async def revise_planned_workout(
    plan_item_id: UUID,
    body: PlannedWorkoutEdit,
    user: CurrentUserDep,
    sessions: Sessions,
) -> PlanItemOut:
    """Revise an unrecorded planned workout; `exercises` replaces the whole list."""
    given = body.model_fields_set
    return plan_item_out(
        await plans.revise_planned_workout(
            sessions,
            _person(user),
            plan_item_id,
            local_date=body.local_date if body.local_date is not None else plans.KEEP,
            local_time=body.local_time if "local_time" in given else plans.KEEP,
            name=body.name,
            activity_type=body.activity_type,
            exercises=None if body.exercises is None else exercises_in(body.exercises),
            focus_goal_id=body.focus_goal_id
            if "focus_goal_id" in given
            else plans.KEEP,
            goal_ids=body.goal_ids,
        )
    )


@router.post("/planned-rest")
async def plan_rest(
    body: PlannedRestIn, user: CurrentUserDep, sessions: Sessions
) -> PlanItemOut:
    """Plan rest on a date (PLAN-7); a date already resting returns that rest."""
    return plan_item_out(
        await plans.plan_rest(
            sessions, _person(user), plan_item_id=body.id, local_date=body.local_date
        )
    )


@router.delete("/plan-items/{plan_item_id}", status_code=204)
async def remove_plan_item(
    plan_item_id: UUID, user: CurrentUserDep, sessions: Sessions
) -> None:
    """Remove an unrecorded plan item; removing it again changes nothing."""
    await plans.remove_plan_item(sessions, _person(user), plan_item_id)


@router.put("/plan-items/{plan_item_id}/outcome")
async def record_outcome(
    plan_item_id: UUID, body: OutcomeIn, user: CurrentUserDep, sessions: Sessions
) -> PlanItemOut:
    """Record or change the outcome; the same outcome again changes nothing."""
    return plan_item_out(
        await plans.record_outcome(
            sessions,
            _person(user),
            plan_item_id,
            outcome=body.outcome,
            reason=body.reason,
            entry_id=body.entry_id,
        )
    )


@router.delete("/plan-items/{plan_item_id}/outcome")
async def clear_outcome(
    plan_item_id: UUID, user: CurrentUserDep, sessions: Sessions
) -> PlanItemOut:
    """Make the plan item unrecorded again; any entry stays in the log."""
    return plan_item_out(
        await plans.clear_outcome(sessions, _person(user), plan_item_id)
    )
