"""Live workouts (T74): start, tick each set, finish; the person's, from the browser.

Agents reach the same services through the tool catalog
(services/tools/live_workouts.py). A workout in progress lives on the server,
so any device resumes it from `GET /api/training-sessions/in-progress`. It is
in no reader of the log until it is finished (services/live_workouts.py).

Included before the training router, so `/training-sessions/in-progress` and
`/training-sessions/start` aren't read as an entry ID.
"""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Response

from koach.dependencies import CurrentUserDep, Sessions
from koach.dtos.plans import (
    InProgressOut,
    LastTimeOut,
    LiveSetIn,
    LiveWorkoutOut,
    MissOut,
    SetFromPlanOut,
    UnplannedStartIn,
    WorkoutFinishIn,
    WorkoutStartIn,
)
from koach.dtos.training import RecordedSetOut
from koach.middleware import request_id
from koach.models.training import Exercise
from koach.routers.plans import plan_item_out
from koach.routers.training import exercise_library, session_out, set_in, set_out
from koach.services import live_workouts, suggestion_runs
from koach.services.auth import CurrentUser
from koach.services.unit_of_work import Actor

router = APIRouter(prefix="/api", tags=["training"])


def _person(user: CurrentUser) -> Actor:
    return Actor(
        user_id=user.user_id,
        source="person",
        interface="web",
        request_id=request_id.get(),
    )


def live_out(
    found: live_workouts.LiveWorkout, library: dict[UUID, Exercise]
) -> LiveWorkoutOut:
    return LiveWorkoutOut(
        session=session_out(found.recorded, library),
        plan_item=None if found.plan is None else plan_item_out(found.plan),
        sets=[
            SetFromPlanOut(
                set_target_id=s.set_target_id,
                set=s.number,
                from_plan=list(s.from_plan),
                changed=list(s.changed),
                stated=list(s.stated),
                unknown=list(s.unknown),
            )
            for s in found.sets
        ],
        suggested_outcome=None
        if found.suggestion is None
        else found.suggestion.outcome,
        misses=[]
        if found.suggestion is None
        else [
            MissOut(
                exercise_id=m.exercise_id,
                set=m.number,
                kind=m.kind,
                planned=m.planned,
                actual=m.actual,
                split=m.split,
            )
            for m in found.suggestion.misses
        ],
        last_time=[
            LastTimeOut(
                exercise_id=exercise_id,
                local_date=day,
                sets=[set_out(row, library) for row in rows],
                note=found.last_notes.get(exercise_id),
            )
            for exercise_id, (day, rows) in found.last_time.items()
        ],
        fulfilled=found.fulfilled,
    )


@router.post("/planned-workouts/{plan_item_id}/start")
async def start_planned_workout(
    plan_item_id: UUID | Literal["auto"],
    body: WorkoutStartIn,
    user: CurrentUserDep,
    sessions: Sessions,
) -> LiveWorkoutOut:
    """Start the planned workout live; its sets are ticked as they're done.

    One workout is in progress at a time: another is 409
    `workout_in_progress`. Repeating the same `id` returns it.
    """
    found = await live_workouts.start_workout(
        sessions,
        _person(user),
        entry_id=body.id,
        plan_item=plan_item_id,
        local_date=body.local_date,
        activity_type=body.activity_type,
        local_time=body.local_time,
    )
    return live_out(found, await exercise_library(sessions, user))


@router.post("/training-sessions/start")
async def start_unplanned_workout(
    body: UnplannedStartIn, user: CurrentUserDep, sessions: Sessions
) -> LiveWorkoutOut:
    """Start a workout that wasn't planned; 409 if another is in progress."""
    found = await live_workouts.start_workout(
        sessions,
        _person(user),
        entry_id=body.id,
        local_date=body.local_date,
        activity_type=body.activity_type,
        local_time=body.local_time,
    )
    return live_out(found, await exercise_library(sessions, user))


@router.get("/training-sessions/in-progress")
async def read_workout_in_progress(
    user: CurrentUserDep, sessions: Sessions, response: Response
) -> InProgressOut:
    """The workout in progress, to resume on any device; `workout` null without."""
    response.headers["Cache-Control"] = "no-store"
    found = await live_workouts.read_in_progress(sessions, user.user_id)
    return InProgressOut(
        workout=None
        if found is None
        else live_out(found, await exercise_library(sessions, user))
    )


@router.put("/training-sessions/{entry_id}/sets/{set_id}")
async def record_set(
    entry_id: UUID,
    set_id: UUID,
    body: LiveSetIn,
    user: CurrentUserDep,
    sessions: Sessions,
) -> RecordedSetOut:
    """Tick a set of a workout in progress under its own ID; again changes
    nothing, and other values edit it. A finished workout is 409."""
    row = await live_workouts.record_set(
        sessions,
        _person(user),
        entry_id,
        set_id,
        set_in(body),
        position=body.position,
    )
    return set_out(row, await exercise_library(sessions, user))


@router.delete("/training-sessions/{entry_id}/sets/{set_id}", status_code=204)
async def remove_set(
    entry_id: UUID, set_id: UUID, user: CurrentUserDep, sessions: Sessions
) -> None:
    """Untick a set of a workout in progress; again changes nothing."""
    await live_workouts.remove_set(sessions, _person(user), entry_id, set_id)


@router.post("/training-sessions/{entry_id}/finish")
async def finish_workout(
    entry_id: UUID, body: WorkoutFinishIn, user: CurrentUserDep, sessions: Sessions
) -> LiveWorkoutOut:
    """Finish the workout: it enters the log, its plan gets its outcome (the
    suggested one unless given) and it counts toward its goals (the defaults
    unless given). Finishing again returns it."""
    goals = body.goals
    found = await live_workouts.finish_workout(
        sessions,
        _person(user),
        entry_id,
        outcome=body.outcome,
        effort=body.effort,
        note=body.note,
        goals=None
        if goals is None
        else live_workouts.FinishGoals(
            tuple(goals.goal_ids), goals.focus_goal_id, goals.none
        ),
    )
    if found.suggestion_queued:
        suggestion_runs.kick(sessions, user.user_id)
    return live_out(found, await exercise_library(sessions, user))
