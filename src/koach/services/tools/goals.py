"""Goal tools: one per goal value and goal status API operation (T18, ADR 0008).

`record_goal_value` records a number the person states, at their explicit
request (SEA-2e, constitution 4.1); goal values are never estimates, so it
takes no estimate flag. An agent may edit or delete any goal value, the
person's too, as the agent mode allows (D22): each write runs through the
catalog's write wrapper, so Read only refuses it, and the agent's credential
is the actor, so the audit log names the agent (constitution 1.4).

Replies are the API's responses, which hold IDs, dates, numbers and states
and no free text; a tool call's `result` keeps only IDs and dates.
"""

from uuid import UUID

from pydantic import BaseModel

from koach.dtos.goals import (
    GoalStatusesOut,
    GoalValueEdit,
    GoalValueFields,
    GoalValueOut,
    GoalValuesOut,
    statuses_out,
)
from koach.services import goals
from koach.services.tools import CatalogTool, ToolCallContext, ToolInput, ToolOutcome


class ReadGoalStatusIn(ToolInput):
    pass


class GoalStatusReply(BaseModel):
    status: GoalStatusesOut


async def _read_status(context: ToolCallContext, _: ReadGoalStatusIn) -> ToolOutcome:
    view = await goals.read_goal_status(context.sessions, context.actor.user_id)
    return ToolOutcome(
        GoalStatusReply(status=statuses_out(view)),
        {
            "season_id": None if view.season_id is None else str(view.season_id),
            "today": view.today.isoformat(),
        },
    )


class ReadGoalValuesIn(ToolInput):
    goal_id: UUID


async def _read_values(context: ToolCallContext, body: ReadGoalValuesIn) -> ToolOutcome:
    found = await goals.list_goal_values(
        context.sessions, context.actor.user_id, body.goal_id
    )
    return ToolOutcome(
        GoalValuesOut(values=[GoalValueOut.model_validate(v) for v in found]),
        {"goal_id": str(body.goal_id)},
    )


class GoalValueReply(BaseModel):
    value: GoalValueOut


def _refs(value: GoalValueOut) -> dict[str, str]:
    return {
        "value_id": str(value.id),
        "goal_id": str(value.goal_id),
        "on_date": value.on_date.isoformat(),
    }


class RecordGoalValueIn(ToolInput, GoalValueFields):
    pass


async def _record(context: ToolCallContext, body: RecordGoalValueIn) -> ToolOutcome:
    recorded = GoalValueOut.model_validate(
        await goals.record_goal_value(
            context.sessions,
            context.actor,
            # The same Turn and position always record the same value (5.7).
            value_id=context.derived_id(),
            goal_id=body.goal_id,
            on_date=body.on_date,
            value=body.value,
        )
    )
    return ToolOutcome(GoalValueReply(value=recorded), _refs(recorded))


class EditGoalValueIn(ToolInput, GoalValueEdit):
    value_id: UUID


async def _edit(context: ToolCallContext, body: EditGoalValueIn) -> ToolOutcome:
    edited = GoalValueOut.model_validate(
        await goals.edit_goal_value(
            context.sessions,
            context.actor,
            body.value_id,
            body.model_dump(exclude_unset=True, exclude={"value_id"}),
        )
    )
    return ToolOutcome(GoalValueReply(value=edited), _refs(edited))


class DeleteGoalValueIn(ToolInput):
    value_id: UUID


class DeletedReply(BaseModel):
    deleted: UUID


async def _delete(context: ToolCallContext, body: DeleteGoalValueIn) -> ToolOutcome:
    await goals.delete_goal_value(context.sessions, context.actor, body.value_id)
    return ToolOutcome(
        DeletedReply(deleted=body.value_id), {"value_id": str(body.value_id)}
    )


GOAL_TOOLS: tuple[CatalogTool, ...] = (
    CatalogTool(
        "read_goal_status",
        "Each current-season goal's status as of today: reached, not yet or not "
        "reached by its end date for an Achievement (kind reach); holding, "
        "slipped, kept, not kept or not known for a State (kind keep), with its "
        "weeks. `value` decided it: kg for body weight and loads, seconds for a "
        "best time (with pace_s_per_km), the goal's unit for goal values; null "
        "means no value yet, never 0. A best time is the fastest over the goal's "
        "distance from any run at least that long, scaled at that run's average "
        "pace: often a training run, so say which run it came from and never call"
        " it a race result or benchmark. An achievement counts only from the day "
        "it was created (counts_from); all_time_best is the best before that too,"
        " shown beside it and never reaching it. Read goals' titles with "
        "read_current_season.",
        "GET /api/goal-status",
        ReadGoalStatusIn,
        _read_status,
        writes=False,
    ),
    CatalogTool(
        "read_goal_values",
        "A goal's recorded values, newest first, in the goal's own unit.",
        "GET /api/goals/{goal_id}/values",
        ReadGoalValuesIn,
        _read_values,
        writes=False,
    ),
    CatalogTool(
        "record_goal_value",
        "Record a number the person states for a goal that reads goal values, in "
        "the goal's own unit, such as a 5 km time in minutes. Never estimate one. "
        "A date holds one value: recording on a date that has one replaces it. "
        "Not before the goal started, not after today, not for a removed goal.",
        "POST /api/goal-values",
        RecordGoalValueIn,
        _record,
        writes=True,
        creates=True,
    ),
    CatalogTool(
        "edit_goal_value",
        "Change a goal value's date or number. Moving it onto a date that has a "
        "value is refused.",
        "PATCH /api/goal-values/{value_id}",
        EditGoalValueIn,
        _edit,
        writes=True,
    ),
    CatalogTool(
        "delete_goal_value",
        "Delete a goal value; the goal's status is worked out again without it.",
        "DELETE /api/goal-values/{value_id}",
        DeleteGoalValueIn,
        _delete,
        writes=True,
        deletes=True,
    ),
)
