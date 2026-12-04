"""Catalog tools for plan items and their outcomes (T15, ADR 0008, D22).

One tool per API operation, each calling the service that operation calls, so
an agent can plan, revise, remove and record outcomes as the person can:
planning a workout from a template, revising an unrecorded one, and recording
Skipped on a plan item the person names. Marking a planned workout done with
a new session is `record_session_from_plan` (T73): Koach expands the plan's
sets and the agent sends only the differences.

Writes go through `call_tool`, so the agent mode applies (Read only refuses
them), the audit log names the agent, and an outcome the agent records has
the agent as source (constitution 1.4). A create takes its ID from the Turn
and position, so a repeated call creates once (3.4). A plan item with an
outcome can't be revised or removed, by the agent or the person (1.2).

Replies are metric. A workout's name and a skip's reason, which the person
wrote, reach the model as `UntrustedText` (constitution 4.3). A tool call's
`result` keeps references only.
"""

from datetime import date, time
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from koach.domain.plan_recording import MissKind, SuggestedOutcome
from koach.domain.plans import OutcomeKind, PlanKind
from koach.domain.training import ActivityType, SetType, metres
from koach.domain.training_digest import Shown
from koach.dtos.entries import EntryGoalOut, entry_goals_out
from koach.models.entries import GoalLinks, Source
from koach.services import plan_recording, plans
from koach.services.tools import (
    CatalogTool,
    ToolCallContext,
    ToolInput,
    ToolInputError,
    ToolOutcome,
    UntrustedText,
)
from koach.services.tools.entries import MAX_SPAN
from koach.services.tools.templates import (
    ExerciseTargetsArg,
    ExerciseTargetsReply,
    exercise_targets,
    set_target_reply,
)
from koach.services.tools.training import (
    DistanceArg,
    LoadArg,
    SplitArg,
    SplitReply,
    splits_in,
)
from koach.services.training_digest import shown_for


class ProgramMarkReply(BaseModel):
    """The program run that planned the workout, and the program's week (T48)."""

    program_run_id: UUID
    program_id: UUID
    name: UntrustedText
    week: int


class PlannedWorkoutReply(BaseModel):
    name: UntrustedText
    activity_type: ActivityType
    template_id: UUID | None
    exercises: list[ExerciseTargetsReply]
    program: ProgramMarkReply | None = None
    # The goals it counts toward, the focus first (T72).
    focus_goal_id: UUID | None = None
    goal_ids: list[UUID] = Field(default_factory=list)


class OutcomeReply(BaseModel):
    outcome: OutcomeKind
    reason: UntrustedText | None
    entry_id: UUID | None
    entry_local_date: date | None
    source: Source
    agent_id: str | None


class PlanItemReply(BaseModel):
    id: UUID
    kind: PlanKind
    local_date: date
    local_time: time | None
    workout: PlannedWorkoutReply | None
    # None: unrecorded, which means unknown, never skipped.
    outcome: OutcomeReply | None


def _plan(found: plans.Plan, shown: Shown | None = None) -> PlanItemReply:
    item, workout, outcome = found.item, found.workout, found.outcome
    return PlanItemReply(
        id=item.id,
        kind=item.kind,
        local_date=item.local_date,
        local_time=item.local_time,
        workout=None
        if workout is None
        else PlannedWorkoutReply(
            name=workout.name,
            activity_type=workout.activity_type,
            template_id=workout.template_id,
            focus_goal_id=found.goals.focus_goal_id,
            goal_ids=list(found.goals.goal_ids),
            program=None
            if found.program is None
            else ProgramMarkReply(
                program_run_id=found.program.run_id,
                program_id=found.program.program_id,
                name=found.program.name,
                week=found.program.week,
            ),
            exercises=[
                ExerciseTargetsReply(
                    exercise_id=e.row.exercise_id,
                    sets=[
                        set_target_reply(s, found.loads, e.row.exercise_id, shown)
                        for s in e.sets
                    ],
                )
                for e in found.exercises
            ],
        ),
        outcome=None
        if outcome is None
        else OutcomeReply(
            outcome=outcome.outcome,
            reason=outcome.reason,
            entry_id=outcome.entry_id,
            entry_local_date=None if found.entry is None else found.entry.local_date,
            source=outcome.source,
            agent_id=outcome.agent_id,
        ),
    )


def _written(found: plans.Plan) -> ToolOutcome:
    return ToolOutcome(
        reply=_plan(found),
        result={
            "plan_item_id": str(found.item.id),
            "local_date": found.item.local_date.isoformat(),
        },
    )


# --- reads ----------------------------------------------------------------------


class ListPlanItemsIn(ToolInput):
    """Plan items dated `start` to `end` inclusive, at most a year apart."""

    start: date
    end: date


class PlanItemsReply(BaseModel):
    plan_items: list[PlanItemReply]


async def _list_plan_items(
    context: ToolCallContext, body: ListPlanItemsIn
) -> ToolOutcome:
    if body.end < body.start or body.end - body.start > MAX_SPAN:
        raise ToolInputError("end is on or after start, at most a year later.")
    found = await plans.list_plan_items(
        context.sessions, context.actor.user_id, body.start, body.end
    )
    shown = await shown_for(context.sessions, context.actor.user_id)
    return ToolOutcome(
        reply=PlanItemsReply(plan_items=[_plan(p, shown) for p in found]),
        result={
            "read": "plan_items",
            "from": body.start.isoformat(),
            "to": body.end.isoformat(),
        },
    )


class PlanItemIn(ToolInput):
    plan_item_id: UUID


async def _read_plan_item(context: ToolCallContext, body: PlanItemIn) -> ToolOutcome:
    found = await plans.get_plan_item(
        context.sessions, context.actor.user_id, body.plan_item_id
    )
    return ToolOutcome(
        reply=_plan(found, await shown_for(context.sessions, context.actor.user_id)),
        result={"read": "plan_item", "plan_item_id": str(body.plan_item_id)},
    )


# --- writes ---------------------------------------------------------------------


class PlanWorkoutIn(ToolInput):
    """Plan from `template_id`, or give `name` and `activity_type`. From a
    template it counts toward the template's goals unless `goal_ids` or
    `focus_goal_id` is given."""

    local_date: date
    local_time: time | None = None
    template_id: UUID | None = None
    name: str | None = Field(default=None, min_length=1, max_length=80)
    activity_type: ActivityType | None = None
    exercises: list[ExerciseTargetsArg] | None = Field(default=None, max_length=50)
    focus_goal_id: UUID | None = None
    goal_ids: list[UUID] | None = Field(default=None, max_length=50)


async def _plan_workout(context: ToolCallContext, body: PlanWorkoutIn) -> ToolOutcome:
    return _written(
        await plans.plan_workout(
            context.sessions,
            context.actor,
            plan_item_id=context.derived_id(),
            local_date=body.local_date,
            local_time=body.local_time,
            template_id=body.template_id,
            name=body.name,
            activity_type=body.activity_type,
            exercises=None
            if body.exercises is None
            else exercise_targets(body.exercises),
            focus_goal_id=body.focus_goal_id,
            goal_ids=body.goal_ids,
        )
    )


class RevisePlannedWorkoutIn(ToolInput):
    """Set what is given; `exercises` and `goal_ids`, when given, replace the
    whole list. `focus_goal_id` null clears the focus."""

    plan_item_id: UUID
    local_date: date | None = None
    local_time: time | None = None
    name: str | None = Field(default=None, min_length=1, max_length=80)
    activity_type: ActivityType | None = None
    exercises: list[ExerciseTargetsArg] | None = Field(default=None, max_length=50)
    focus_goal_id: UUID | None = None
    goal_ids: list[UUID] | None = Field(default=None, max_length=50)


async def _revise_planned_workout(
    context: ToolCallContext, body: RevisePlannedWorkoutIn
) -> ToolOutcome:
    given = body.model_fields_set
    for name in ("local_date", "name", "activity_type", "exercises", "goal_ids"):
        if name in given and getattr(body, name) is None:
            raise ToolInputError(f"{name} can't be null.")
    return _written(
        await plans.revise_planned_workout(
            context.sessions,
            context.actor,
            body.plan_item_id,
            local_date=plans.KEEP if body.local_date is None else body.local_date,
            local_time=body.local_time if "local_time" in given else plans.KEEP,
            name=body.name,
            activity_type=body.activity_type,
            exercises=None
            if body.exercises is None
            else exercise_targets(body.exercises),
            focus_goal_id=body.focus_goal_id
            if "focus_goal_id" in given
            else plans.KEEP,
            goal_ids=body.goal_ids,
        )
    )


class PlanRestIn(ToolInput):
    local_date: date


async def _plan_rest(context: ToolCallContext, body: PlanRestIn) -> ToolOutcome:
    return _written(
        await plans.plan_rest(
            context.sessions,
            context.actor,
            plan_item_id=context.derived_id(),
            local_date=body.local_date,
        )
    )


class RemovedReply(BaseModel):
    plan_item_id: UUID
    removed: bool


async def _remove_plan_item(context: ToolCallContext, body: PlanItemIn) -> ToolOutcome:
    await plans.remove_plan_item(context.sessions, context.actor, body.plan_item_id)
    return ToolOutcome(
        reply=RemovedReply(plan_item_id=body.plan_item_id, removed=True),
        result={"removed": str(body.plan_item_id), "kind": "plan_item"},
    )


class RecordOutcomeIn(ToolInput):
    """`entry_id` names a training session already in the log: the one that
    fulfils a planned workout, or what happened instead of a plan item."""

    plan_item_id: UUID
    outcome: OutcomeKind
    reason: str | None = Field(default=None, max_length=500)
    entry_id: UUID | None = None


async def _record_outcome(
    context: ToolCallContext, body: RecordOutcomeIn
) -> ToolOutcome:
    return _written(
        await plans.record_outcome(
            context.sessions,
            context.actor,
            body.plan_item_id,
            outcome=body.outcome,
            reason=body.reason,
            entry_id=body.entry_id,
        )
    )


async def _clear_outcome(context: ToolCallContext, body: PlanItemIn) -> ToolOutcome:
    return _written(
        await plans.clear_outcome(context.sessions, context.actor, body.plan_item_id)
    )


# --- recording from the plan (T73) -----------------------------------------------


class PlanSetChangeArg(ToolInput):
    """One thing that went differently. `set` is the set's number among that
    exercise's sets in the plan, from 1, as read_plan_item lists them; leave
    it out to add a set. Give only what changed (bench set 3 was 4 reps: set
    3, reps 4), or `remove` for a set not done. Never fill in what the person
    didn't say."""

    exercise_id: UUID
    set: int | None = Field(default=None, ge=1, le=200)
    remove: bool = False
    set_type: SetType = "working"
    reps: int | None = Field(default=None, ge=0, le=1000)
    duration_seconds: int | None = Field(default=None, ge=0, le=86_400)
    distance: DistanceArg | None = None
    load: LoadArg | None = None


class RecordSessionFromPlanIn(ToolInput):
    """`plan_item_id` is the planned workout, or "auto" to find the one
    unrecorded planned workout of `activity_type` on `local_date`."""

    plan_item_id: UUID | Literal["auto"]
    changes: list[PlanSetChangeArg] = Field(default_factory=list, max_length=200)
    # Left out: the suggested one (done when every working set met its target).
    outcome: SuggestedOutcome | None = None
    # The day it was done; the plan's date when left out.
    local_date: date | None = None
    activity_type: ActivityType | None = None
    local_time: time | None = None
    # A run's whole time and distance, when said; otherwise its segments' sums.
    duration_seconds: int | None = Field(default=None, ge=0, le=86_400)
    distance: DistanceArg | None = None
    effort: int | None = Field(default=None, ge=1, le=10)
    note: str | None = Field(default=None, max_length=4000)
    # A run's splits in order, when said (mile by mile, the last often
    # shorter). A steady run's splits judge its pace: one slow mile is a miss.
    splits: list[SplitArg] = Field(default_factory=list, max_length=200)


class SetFromPlanReply(BaseModel):
    exercise_id: UUID
    # The set's number in the plan; null for a set the plan didn't have.
    set: int | None
    reps: int | None
    duration_seconds: int | None
    distance_m: Decimal | None
    load_kg: Decimal | None
    from_plan: list[str]
    changed: list[str]
    stated: list[str]
    # Unknown: ask the person once for these, never guess them.
    unknown: list[str]


class MissReply(BaseModel):
    exercise_id: UUID
    set: int
    kind: MissKind
    planned: Decimal | None
    actual: Decimal | None
    # A steady run's slow split, from 1, when its splits judged its pace.
    split: int | None = None


class PlanRecordingReply(BaseModel):
    entry_id: UUID
    plan_item: PlanItemReply
    sets: list[SetFromPlanReply]
    splits: list[SplitReply]
    suggested_outcome: SuggestedOutcome
    misses: list[MissReply]
    goal_links: GoalLinks
    goals: list[EntryGoalOut]


async def _record_session_from_plan(
    context: ToolCallContext, body: RecordSessionFromPlanIn
) -> ToolOutcome:
    found = await plan_recording.record_session_from_plan(
        context.sessions,
        context.actor,
        body.plan_item_id,
        entry_id=context.derived_id(),
        changes=[
            plan_recording.change_in(
                c.exercise_id,
                number=c.set,
                remove=c.remove,
                set_type=c.set_type,
                reps=c.reps,
                duration_seconds=c.duration_seconds,
                distance=None
                if c.distance is None
                else (c.distance.value, c.distance.unit),
                load=None if c.load is None else (c.load.value, c.load.unit),
            )
            for c in body.changes
        ],
        outcome=body.outcome,
        local_date=body.local_date,
        activity_type=body.activity_type,
        local_time=body.local_time,
        duration_seconds=body.duration_seconds,
        distance_m=None
        if body.distance is None
        else metres(body.distance.value, body.distance.unit),
        effort=body.effort,
        note=body.note,
        splits=splits_in(body.splits),
    )
    recorded = found.recorded
    entry_id = recorded.entry.id
    return ToolOutcome(
        reply=PlanRecordingReply(
            entry_id=entry_id,
            plan_item=_plan(found.plan),
            sets=[
                SetFromPlanReply(
                    exercise_id=row.exercise_id,
                    set=account.number,
                    reps=row.reps,
                    duration_seconds=row.duration_seconds,
                    distance_m=row.distance_m,
                    load_kg=row.load_kg,
                    from_plan=list(account.from_plan),
                    changed=list(account.changed),
                    stated=list(account.stated),
                    unknown=list(account.unknown),
                )
                for row, account in zip(recorded.sets, found.sets, strict=True)
            ],
            splits=[
                SplitReply(duration_seconds=s.duration_seconds, distance_m=s.distance_m)
                for s in recorded.splits
            ],
            suggested_outcome=found.suggestion.outcome,
            misses=[
                MissReply(
                    exercise_id=m.exercise_id,
                    set=m.number,
                    kind=m.kind,
                    planned=m.planned,
                    actual=m.actual,
                    split=m.split,
                )
                for m in found.suggestion.misses
            ],
            goal_links=recorded.entry.goal_links,
            goals=[]
            if recorded.goals is None
            else entry_goals_out(recorded.goals).goals,
        ),
        result={
            "entry_id": str(entry_id),
            "kind": "training_session",
            "local_date": recorded.entry.local_date.isoformat(),
            "fulfilled": str(found.plan.item.id),
        },
        entry_id=entry_id,
    )


PLAN_TOOLS: tuple[CatalogTool, ...] = (
    CatalogTool(
        name="list_plan_items",
        description=(
            "The person's plan items dated start to end: planned workouts, with "
            "their exercises and set targets, and planned rest, each with its "
            "outcome. No outcome means unrecorded: unknown, never skipped."
        ),
        operation="GET /api/plan-items",
        input=ListPlanItemsIn,
        run=_list_plan_items,
        writes=False,
    ),
    CatalogTool(
        name="read_plan_item",
        description="One plan item with its targets and outcome.",
        operation="GET /api/plan-items/{plan_item_id}",
        input=PlanItemIn,
        run=_read_plan_item,
        writes=False,
    ),
    CatalogTool(
        name="plan_workout",
        description=(
            "Plan a workout on a date as the person asked: from one of their "
            "templates (template_id from list_templates), which copies its "
            "targets, or with a name and activity type and, for strength work, "
            "its exercises and set targets. Percentage loads aren't available "
            "yet: give the load itself. From a template it counts toward the "
            "template's goals; give goal_ids and focus_goal_id to set others."
        ),
        operation="POST /api/planned-workouts",
        input=PlanWorkoutIn,
        run=_plan_workout,
        writes=True,
        creates=True,
    ),
    CatalogTool(
        name="revise_planned_workout",
        description=(
            "Change a planned workout that has no outcome yet, as the person "
            "asked: move it, rename it, or send `exercises` to replace its whole "
            "list of exercises and set targets, or goal_ids and focus_goal_id "
            "for the goals it counts toward. One with an outcome can't change."
        ),
        operation="PATCH /api/planned-workouts/{plan_item_id}",
        input=RevisePlannedWorkoutIn,
        run=_revise_planned_workout,
        writes=True,
    ),
    CatalogTool(
        name="plan_rest",
        description=(
            "Plan rest on a date the person asked to rest. A date has one planned "
            "rest; planning it again returns that one."
        ),
        operation="POST /api/planned-rest",
        input=PlanRestIn,
        run=_plan_rest,
        writes=True,
        creates=True,
    ),
    CatalogTool(
        name="remove_plan_item",
        description=(
            "Remove a planned workout or planned rest the person asked you to "
            "remove. One with an outcome stays; clear its outcome first only if "
            "they ask."
        ),
        operation="DELETE /api/plan-items/{plan_item_id}",
        input=PlanItemIn,
        run=_remove_plan_item,
        writes=True,
        deletes=True,
    ),
    CatalogTool(
        name="record_session_from_plan",
        description=(
            'Record a planned workout the person did: "did it as planned" '
            'sends no changes, and "as planned, except…" sends only what was '
            "different. Koach records the plan's sets itself, with each load "
            "resolved for that day, and marks the plan done or partly done (the "
            "suggested outcome unless they said). Use this, not "
            "record_training_session, whenever the session was a planned "
            "workout. The reply lists each set: which values came from the "
            "plan, which changed, and which are unknown (a reps range, a "
            "run's time). Tell them what you recorded and ask once for what's "
            "unknown; never guess it. Tell them the goals it counts toward. "
            "When they give a run's splits, send them as `splits`, in order."
        ),
        operation="POST /api/planned-workouts/{plan_item_id}/record",
        input=RecordSessionFromPlanIn,
        run=_record_session_from_plan,
        writes=True,
    ),
    CatalogTool(
        name="record_outcome",
        description=(
            "Record or change what became of a plan item the person names: done, "
            "partly_done, skipped (with their reason, if they gave one) or "
            "replaced (entry_id of the training session that happened instead). "
            "To mark a planned workout done with a new session, use "
            "record_training_session with fulfils instead. Never record an "
            "outcome the person didn't tell you."
        ),
        operation="PUT /api/plan-items/{plan_item_id}/outcome",
        input=RecordOutcomeIn,
        run=_record_outcome,
        writes=True,
    ),
    CatalogTool(
        name="clear_outcome",
        description=(
            "Clear a plan item's outcome when the person asks, so it is "
            "unrecorded again. Any session it linked stays in the log."
        ),
        operation="DELETE /api/plan-items/{plan_item_id}/outcome",
        input=PlanItemIn,
        run=_clear_outcome,
        writes=True,
        deletes=True,
    ),
)
