"""Catalog tools for live workouts (T74, ADR 0008).

One tool per API operation, each calling the service that operation calls, so
an agent can start a workout, tick and untick its sets and finish it, as the
person can on the live screen. Writes go through `call_tool`, so the agent
mode applies and each write keeps the agent as its source (constitution 1.4).
A start takes its entry ID from the Turn and position, and a set its own ID,
so a repeated call records once (3.4).

A workout in progress is in no read of the log (list_training_sessions,
list_entries, progress, records) until it is finished; read it with
read_workout_in_progress. Replies are metric.
"""

from datetime import date, datetime, time
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from koach.domain.plan_recording import SuggestedOutcome
from koach.domain.training import ActivityType, SetType
from koach.dtos.entries import EntryGoalOut, entry_goals_out
from koach.models.entries import GoalLinks
from koach.models.training import RecordedSet
from koach.services import live_workouts, training
from koach.services.tools import (
    CatalogTool,
    ToolCallContext,
    ToolInput,
    ToolInputError,
    ToolOutcome,
    UntrustedText,
)
from koach.services.tools.plans import MissReply, PlanItemReply, _plan
from koach.services.tools.training import DistanceArg, LoadArg, SetReply


class LiveSetReply(SetReply):
    # The set's own ID: send it as `set_id` to change or remove the set.
    set_id: UUID
    # Its number among the exercise's sets in the plan; null when added.
    set: int | None = None
    from_plan: list[str] = Field(default_factory=list)
    changed: list[str] = Field(default_factory=list)
    stated: list[str] = Field(default_factory=list)
    # Unknown: ask the person once for these, never guess them.
    unknown: list[str] = Field(default_factory=list)


class LastTimeReply(BaseModel):
    exercise_id: UUID
    local_date: date
    sets: list[SetReply]
    # The person's own note on the exercise that session.
    note: UntrustedText | None = None


class LiveWorkoutReply(BaseModel):
    entry_id: UUID
    local_date: date
    activity_type: ActivityType
    started_at: datetime | None
    # Null while in progress.
    finished_at: datetime | None
    duration_seconds: int | None
    effort: int | None
    note: UntrustedText | None = None
    # The person's own note on an exercise today, by exercise ID.
    exercise_notes: dict[UUID, UntrustedText] = Field(default_factory=dict)
    # The plan it started from, its set targets numbered from 1 per exercise.
    plan_item: PlanItemReply | None
    sets: list[LiveSetReply]
    suggested_outcome: SuggestedOutcome | None
    misses: list[MissReply]
    last_time: list[LastTimeReply]
    # In progress: what Finish links unless told otherwise. Finished: linked.
    goal_links: GoalLinks
    goals: list[EntryGoalOut]
    # The plan item a finished workout fulfils.
    fulfilled: UUID | None


def _set(row: RecordedSet) -> SetReply:
    return SetReply(
        exercise_id=row.exercise_id,
        set_type=row.set_type,
        reps=row.reps,
        duration_seconds=row.duration_seconds,
        distance_m=row.distance_m,
        load_kg=row.load_kg,
        effort=row.effort,
        set_target_id=row.set_target_id,
    )


def live_reply(found: live_workouts.LiveWorkout) -> LiveWorkoutReply:
    recorded = found.recorded
    accounts = found.sets or [None] * len(recorded.sets)
    return LiveWorkoutReply(
        entry_id=recorded.entry.id,
        local_date=recorded.entry.local_date,
        activity_type=recorded.session.activity_type,
        started_at=recorded.session.started_at,
        finished_at=recorded.session.finished_at,
        duration_seconds=recorded.session.duration_seconds,
        effort=recorded.session.effort,
        note=recorded.session.note,
        exercise_notes=dict(recorded.exercise_notes),
        plan_item=None if found.plan is None else _plan(found.plan),
        sets=[
            LiveSetReply(
                **_set(row).model_dump(),
                set_id=row.id,
                set=None if account is None else account.number,
                from_plan=[] if account is None else list(account.from_plan),
                changed=[] if account is None else list(account.changed),
                stated=[] if account is None else list(account.stated),
                unknown=[] if account is None else list(account.unknown),
            )
            for row, account in zip(recorded.sets, accounts, strict=True)
        ],
        suggested_outcome=None
        if found.suggestion is None
        else found.suggestion.outcome,
        misses=[]
        if found.suggestion is None
        else [
            MissReply(
                exercise_id=m.exercise_id,
                set=m.number,
                kind=m.kind,
                planned=m.planned,
                actual=m.actual,
            )
            for m in found.suggestion.misses
        ],
        last_time=[
            LastTimeReply(
                exercise_id=exercise_id,
                local_date=day,
                sets=[_set(r) for r in rows],
                note=found.last_notes.get(exercise_id),
            )
            for exercise_id, (day, rows) in found.last_time.items()
        ],
        goal_links=recorded.entry.goal_links
        if recorded.goals is None
        else recorded.goals.goal_links,
        goals=[] if recorded.goals is None else entry_goals_out(recorded.goals).goals,
        fulfilled=found.fulfilled,
    )


def _outcome(found: live_workouts.LiveWorkout, *, started: bool = False) -> ToolOutcome:
    entry = found.recorded.entry
    result: dict[str, str] = {
        "entry_id": str(entry.id),
        "kind": "training_session",
        "local_date": entry.local_date.isoformat(),
    }
    if found.fulfilled is not None:
        result["fulfilled"] = str(found.fulfilled)
    return ToolOutcome(
        reply=live_reply(found),
        result=result,
        entry_id=entry.id,
        # A start from "auto" names the plan item it found, so the offer's
        # Apply starts the workout its line named (D39, T74).
        resolved=(
            {"plan_item_id": found.plan.item.id}
            if started and found.plan is not None
            else None
        ),
    )


class StartWorkoutIn(ToolInput):
    """`plan_item_id` is the planned workout, or "auto" to find the one
    unrecorded planned workout of `activity_type` on `local_date`."""

    plan_item_id: UUID | Literal["auto"]
    # The day it is done; the plan's date when left out.
    local_date: date | None = None
    activity_type: ActivityType | None = None
    local_time: time | None = None


async def _start_workout(context: ToolCallContext, body: StartWorkoutIn) -> ToolOutcome:
    return _outcome(
        await live_workouts.start_workout(
            context.sessions,
            context.actor,
            entry_id=context.derived_id(),
            plan_item=body.plan_item_id,
            local_date=body.local_date,
            activity_type=body.activity_type,
            local_time=body.local_time,
        ),
        started=True,
    )


class StartUnplannedWorkoutIn(ToolInput):
    local_date: date
    activity_type: ActivityType
    local_time: time | None = None


async def _start_unplanned_workout(
    context: ToolCallContext, body: StartUnplannedWorkoutIn
) -> ToolOutcome:
    return _outcome(
        await live_workouts.start_workout(
            context.sessions,
            context.actor,
            entry_id=context.derived_id(),
            local_date=body.local_date,
            activity_type=body.activity_type,
            local_time=body.local_time,
        )
    )


class ReadWorkoutInProgressIn(ToolInput):
    pass


class InProgressReply(BaseModel):
    workout: LiveWorkoutReply | None


async def _read_workout_in_progress(
    context: ToolCallContext, _: ReadWorkoutInProgressIn
) -> ToolOutcome:
    found = await live_workouts.read_in_progress(
        context.sessions, context.actor.user_id
    )
    return ToolOutcome(
        reply=InProgressReply(workout=None if found is None else live_reply(found)),
        result={"read": "workout_in_progress"},
    )


class RecordSetIn(ToolInput):
    """One set the person did in the workout in progress. For a planned set,
    send its `set_target_id` (from the plan's set targets) and only the
    values they gave or the plan fixes; leave out what is unknown, never 0.
    Leave `set_id` out for a new set; send a set's `set_id` to change it."""

    entry_id: UUID
    set_id: UUID | None = None
    exercise_id: UUID
    set_target_id: UUID | None = None
    set_type: SetType = "working"
    reps: int | None = Field(default=None, ge=0, le=1000)
    duration_seconds: int | None = Field(default=None, ge=0, le=86_400)
    distance: DistanceArg | None = None
    load: LoadArg | None = None
    effort: int | None = Field(default=None, ge=1, le=10)


async def _record_set(context: ToolCallContext, body: RecordSetIn) -> ToolOutcome:
    set_id = body.set_id or context.derived_id()
    row = await live_workouts.record_set(
        context.sessions,
        context.actor,
        body.entry_id,
        set_id,
        training.set_in(
            body.exercise_id,
            set_type=body.set_type,
            reps=body.reps,
            duration_seconds=body.duration_seconds,
            distance=None
            if body.distance is None
            else (body.distance.value, body.distance.unit),
            load=None if body.load is None else (body.load.value, body.load.unit),
            effort=body.effort,
            set_target_id=body.set_target_id,
        ),
    )
    return ToolOutcome(
        reply=LiveSetReply(**_set(row).model_dump(), set_id=row.id),
        result={"entry_id": str(body.entry_id), "set_id": str(row.id)},
    )


class RemoveSetIn(ToolInput):
    entry_id: UUID
    set_id: UUID


class RemovedReply(BaseModel):
    removed: bool


async def _remove_set(context: ToolCallContext, body: RemoveSetIn) -> ToolOutcome:
    await live_workouts.remove_set(
        context.sessions, context.actor, body.entry_id, body.set_id
    )
    return ToolOutcome(
        reply=RemovedReply(removed=True),
        result={"entry_id": str(body.entry_id), "set_id": str(body.set_id)},
    )


class FinishWorkoutIn(ToolInput):
    """Finish the workout in progress. Leave `outcome` out for the suggested
    one, and the goals out for the defaults; send `goal_ids` (and
    `focus_goal_id`) or `none` only when the person said."""

    entry_id: UUID
    outcome: SuggestedOutcome | None = None
    effort: int | None = Field(default=None, ge=1, le=10)
    note: str | None = Field(default=None, max_length=4000)
    goal_ids: list[UUID] | None = Field(default=None, max_length=50)
    focus_goal_id: UUID | None = None
    none: bool = False


async def _finish_workout(
    context: ToolCallContext, body: FinishWorkoutIn
) -> ToolOutcome:
    if body.focus_goal_id is not None and body.goal_ids is None:
        raise ToolInputError("Give goal_ids with focus_goal_id.")
    goals = (
        live_workouts.FinishGoals(
            tuple(body.goal_ids or ()), body.focus_goal_id, body.none
        )
        if body.goal_ids is not None or body.none
        else None
    )
    return _outcome(
        await live_workouts.finish_workout(
            context.sessions,
            context.actor,
            body.entry_id,
            outcome=body.outcome,
            effort=body.effort,
            note=body.note,
            goals=goals,
        )
    )


LIVE_WORKOUT_TOOLS: tuple[CatalogTool, ...] = (
    CatalogTool(
        name="start_workout",
        description=(
            "Start a planned workout live, when the person says they're "
            "starting it now: Koach keeps it in progress, and the person ticks "
            "each set on their screen as they go. Only one workout is in "
            "progress at a time. For a workout already done, use "
            "record_session_from_plan instead. The reply lists the plan's set "
            "targets and what they did last time."
        ),
        operation="POST /api/planned-workouts/{plan_item_id}/start",
        input=StartWorkoutIn,
        run=_start_workout,
        writes=True,
        creates=True,
    ),
    CatalogTool(
        name="start_unplanned_workout",
        description=(
            "Start a workout no plan holds, live, when the person says they're "
            "starting one now. Only one workout is in progress at a time."
        ),
        operation="POST /api/training-sessions/start",
        input=StartUnplannedWorkoutIn,
        run=_start_unplanned_workout,
        writes=True,
        creates=True,
    ),
    CatalogTool(
        name="read_workout_in_progress",
        description=(
            "The workout in progress, if any: its plan, each set ticked so far "
            "(with its set_id) against the plan, and what they did last time. "
            "Read it before recording a set the person tells you about mid-"
            "workout. It's in no other read until it's finished."
        ),
        operation="GET /api/training-sessions/in-progress",
        input=ReadWorkoutInProgressIn,
        run=_read_workout_in_progress,
        writes=False,
    ),
    CatalogTool(
        name="record_set",
        description=(
            "Record one set the person did in the workout in progress ('bench "
            "set 3 was 4'), or change one already ticked by its set_id. The "
            "same call again records it once."
        ),
        operation="PUT /api/training-sessions/{entry_id}/sets/{set_id}",
        input=RecordSetIn,
        run=_record_set,
        writes=True,
        creates=True,
    ),
    CatalogTool(
        name="remove_set",
        description=(
            "Remove a set from the workout in progress, by its set_id, when the "
            "person says it wasn't done."
        ),
        operation="DELETE /api/training-sessions/{entry_id}/sets/{set_id}",
        input=RemoveSetIn,
        run=_remove_set,
        writes=True,
        deletes=True,
    ),
    CatalogTool(
        name="finish_workout",
        description=(
            "Finish the workout in progress when the person says they're done. "
            "It then enters the log, marks its plan done or partly done (the "
            "suggested outcome unless they said) and counts toward its goals. "
            "Tell them what was recorded and the outcome."
        ),
        operation="POST /api/training-sessions/{entry_id}/finish",
        input=FinishWorkoutIn,
        run=_finish_workout,
        writes=True,
    ),
)
