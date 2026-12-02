"""Catalog tools for plan items and their outcomes (T15, ADR 0008, D22).

One tool per API operation, each calling the service that operation calls, so
an agent can plan, revise, remove and record outcomes as the person can:
planning a workout from a template, revising an unrecorded one, and recording
Skipped on a plan item the person names. Marking a planned workout done with
a new session is `record_training_session` with `fulfils`.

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
from uuid import UUID

from pydantic import BaseModel, Field

from koach.domain.plans import OutcomeKind, PlanKind
from koach.domain.training import ActivityType
from koach.models.entries import Source
from koach.services import plans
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


def _plan(found: plans.Plan) -> PlanItemReply:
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
                    sets=[set_target_reply(s, found.loads) for s in e.sets],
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
    return ToolOutcome(
        reply=PlanItemsReply(plan_items=[_plan(p) for p in found]),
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
        reply=_plan(found),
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
