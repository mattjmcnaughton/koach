"""Season tools: one per seasons API operation (T16, ADR 0008, D22).

Agents can do what the person can on Season: read it, start seasons and make
one current, add, edit and remove goals, systems and habits, set habit targets
and answer or clear check-ins, including those the person set up. Each write
runs through the catalog's write wrapper, so Read only refuses it; the agent's
credential is the actor, so the audit log names the agent (constitution 1.4).

A tool takes its API operation's fields (`dtos.seasons.*Fields`) and derives
the ID of what it creates from the Turn and the call's position, so running
the call again creates nothing new (TDD 5.7). Replies wrap the person's own
words, such as titles and cues, as untrusted data (constitution 4.3); a tool
call's `result` keeps only IDs and dates.
"""

import uuid
from collections.abc import Sequence
from datetime import date
from typing import Any
from uuid import UUID

from pydantic import BaseModel, RootModel
from pydantic_core import to_jsonable_python

from koach.dtos.goals import seasons_out
from koach.dtos.seasons import (
    CheckInOut,
    FirstSystemFields,
    GoalEdit,
    GoalFields,
    GoalOut,
    HabitEdit,
    HabitFields,
    HabitOut,
    SeasonEdit,
    SeasonFields,
    SystemEdit,
    SystemFields,
    TargetIn,
    TargetOut,
    measure,
    reading,
    season_out,
    system_out,
    target,
    tree_out,
)
from koach.services import goals, seasons
from koach.services.tools import (
    UNTRUSTED_KEY,
    CatalogTool,
    ToolCallContext,
    ToolInput,
    ToolOutcome,
)

# Every free-text field of the season DTOs: the person's (or an agent's) words.
FREE_TEXT = frozenset({"name", "title", "identity", "when_where", "cue", "unit"})


class SeasonReply(RootModel[dict[str, Any]]):
    """A tool's reply: the API's response, with free text wrapped as data."""


def _wrap(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            key: {UNTRUSTED_KEY: item}
            if key in FREE_TEXT and isinstance(item, str)
            else _wrap(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_wrap(item) for item in value]
    return value


def _reply(**parts: BaseModel | Sequence[BaseModel] | None) -> SeasonReply:
    return SeasonReply(_wrap(to_jsonable_python(parts)))


def _refs(**ids: UUID | date | None) -> dict[str, Any]:
    return to_jsonable_python(ids)


def _changes(body: BaseModel, key: str) -> dict[str, Any]:
    """The fields an edit tool was given, as the API's PATCH body."""
    return body.model_dump(exclude_unset=True, exclude={key})


# --- reads --------------------------------------------------------------------


class ReadSeasonsIn(ToolInput):
    pass


async def _read_seasons(context: ToolCallContext, _: ReadSeasonsIn) -> ToolOutcome:
    found = await goals.seasons_with_goals(context.sessions, context.actor.user_id)
    return ToolOutcome(_reply(seasons=seasons_out(found).seasons), {"read": "seasons"})


class ReadCurrentSeasonIn(ToolInput):
    # A day of the periods to show; today when left out.
    on: date | None = None


async def _read_current(
    context: ToolCallContext, body: ReadCurrentSeasonIn
) -> ToolOutcome:
    view = await seasons.read_current_season(
        context.sessions, context.actor.user_id, body.on
    )
    return ToolOutcome(
        _reply(current=None if view is None else tree_out(view)),
        _refs(season_id=None if view is None else view.season.id, on=body.on),
    )


class ReadSeasonIn(ToolInput):
    season_id: UUID
    on: date | None = None


async def _read_season(context: ToolCallContext, body: ReadSeasonIn) -> ToolOutcome:
    view = await seasons.read_season(
        context.sessions, context.actor.user_id, body.season_id, body.on
    )
    return ToolOutcome(
        _reply(season=tree_out(view)), _refs(season_id=body.season_id, on=body.on)
    )


# --- seasons ------------------------------------------------------------------


class CreateSeasonIn(ToolInput, SeasonFields):
    pass


async def _create_season(context: ToolCallContext, body: CreateSeasonIn) -> ToolOutcome:
    season = await seasons.create_season(
        context.sessions,
        context.actor,
        season_id=context.derived_id(),
        name=body.name,
        starts_on=body.starts_on,
        ends_on=body.ends_on,
        current=body.current,
    )
    return ToolOutcome(_reply(season=season_out(season)), _refs(season_id=season.id))


class EditSeasonIn(ToolInput, SeasonEdit):
    season_id: UUID


async def _edit_season(context: ToolCallContext, body: EditSeasonIn) -> ToolOutcome:
    season = await seasons.edit_season(
        context.sessions,
        context.actor,
        body.season_id,
        _changes(body, "season_id"),
    )
    return ToolOutcome(_reply(season=season_out(season)), _refs(season_id=season.id))


class MakeSeasonCurrentIn(ToolInput):
    season_id: UUID


async def _make_current(
    context: ToolCallContext, body: MakeSeasonCurrentIn
) -> ToolOutcome:
    season = await seasons.make_season_current(
        context.sessions, context.actor, body.season_id
    )
    return ToolOutcome(_reply(season=season_out(season)), _refs(season_id=season.id))


# --- goals --------------------------------------------------------------------


class FirstSystemArg(FirstSystemFields):
    """The goal's first system. `id`, as its API operation takes, lets later
    writes in the same offer add habits to it; left out, Koach derives one."""

    id: UUID | None = None


class AddGoalIn(ToolInput, GoalFields):
    first_system: FirstSystemArg | None = None


async def _add_goal(context: ToolCallContext, body: AddGoalIn) -> ToolOutcome:
    goal_id = context.derived_id()
    first = body.first_system
    goal, system = await seasons.add_goal(
        context.sessions,
        context.actor,
        goal_id=goal_id,
        season_id=body.season_id,
        title=body.title,
        identity=body.identity,
        started_on=body.started_on,
        reading=reading(body),
        system_id=None
        if first is None
        else first.id or uuid.uuid5(goal_id, "first-system"),
        system_title=None if first is None else first.title,
        when_where=None if first is None else first.when_where,
        system_ids=body.system_ids,
    )
    return ToolOutcome(
        _reply(
            goal=GoalOut.model_validate(goal),
            system=None if system is None else system_out(system),
        ),
        _refs(goal_id=goal.id, system_id=None if system is None else system.system.id),
    )


class EditGoalIn(ToolInput, GoalEdit):
    goal_id: UUID


async def _edit_goal(context: ToolCallContext, body: EditGoalIn) -> ToolOutcome:
    goal = await seasons.edit_goal(
        context.sessions, context.actor, body.goal_id, _changes(body, "goal_id")
    )
    return ToolOutcome(
        _reply(goal=GoalOut.model_validate(goal)), _refs(goal_id=goal.id)
    )


class RemoveGoalIn(ToolInput):
    goal_id: UUID


async def _remove_goal(context: ToolCallContext, body: RemoveGoalIn) -> ToolOutcome:
    goal = await seasons.remove_goal(context.sessions, context.actor, body.goal_id)
    return ToolOutcome(
        _reply(goal=GoalOut.model_validate(goal)),
        _refs(goal_id=goal.id, ended_on=goal.ended_on),
    )


# --- systems ------------------------------------------------------------------


class AddSystemIn(ToolInput, SystemFields):
    pass


async def _add_system(context: ToolCallContext, body: AddSystemIn) -> ToolOutcome:
    system = await seasons.add_system(
        context.sessions,
        context.actor,
        system_id=context.derived_id(),
        goal_ids=body.goal_ids,
        title=body.title,
        when_where=body.when_where,
        started_on=body.started_on,
    )
    return ToolOutcome(
        _reply(system=system_out(system)), _refs(system_id=system.system.id)
    )


class EditSystemIn(ToolInput, SystemEdit):
    system_id: UUID


async def _edit_system(context: ToolCallContext, body: EditSystemIn) -> ToolOutcome:
    system = await seasons.edit_system(
        context.sessions, context.actor, body.system_id, _changes(body, "system_id")
    )
    return ToolOutcome(
        _reply(system=system_out(system)), _refs(system_id=system.system.id)
    )


class RemoveSystemIn(ToolInput):
    system_id: UUID


async def _remove_system(context: ToolCallContext, body: RemoveSystemIn) -> ToolOutcome:
    system = await seasons.remove_system(
        context.sessions, context.actor, body.system_id
    )
    return ToolOutcome(
        _reply(system=system_out(system)),
        _refs(system_id=system.system.id, ended_on=system.system.ended_on),
    )


# --- habits -------------------------------------------------------------------


class AddHabitIn(ToolInput, HabitFields):
    pass


async def _add_habit(context: ToolCallContext, body: AddHabitIn) -> ToolOutcome:
    habit, written = await seasons.add_habit(
        context.sessions,
        context.actor,
        habit_id=context.derived_id(),
        system_id=body.system_id,
        title=body.title,
        cue=body.cue,
        started_on=body.started_on,
        measure=measure(body),
        target=None if body.target is None else target(body.target),
    )
    return ToolOutcome(
        _reply(
            habit=HabitOut.model_validate(habit),
            target=None if written is None else TargetOut.model_validate(written),
        ),
        _refs(habit_id=habit.id),
    )


class EditHabitIn(ToolInput, HabitEdit):
    habit_id: UUID


async def _edit_habit(context: ToolCallContext, body: EditHabitIn) -> ToolOutcome:
    habit = await seasons.edit_habit(
        context.sessions, context.actor, body.habit_id, _changes(body, "habit_id")
    )
    return ToolOutcome(
        _reply(habit=HabitOut.model_validate(habit)), _refs(habit_id=habit.id)
    )


class RemoveHabitIn(ToolInput):
    habit_id: UUID


async def _remove_habit(context: ToolCallContext, body: RemoveHabitIn) -> ToolOutcome:
    habit = await seasons.remove_habit(context.sessions, context.actor, body.habit_id)
    return ToolOutcome(
        _reply(habit=HabitOut.model_validate(habit)),
        _refs(habit_id=habit.id, ended_on=habit.ended_on),
    )


class SetHabitTargetIn(ToolInput, TargetIn):
    habit_id: UUID
    effective_from: date


async def _set_target(context: ToolCallContext, body: SetHabitTargetIn) -> ToolOutcome:
    written = await seasons.set_habit_target(
        context.sessions,
        context.actor,
        body.habit_id,
        body.effective_from,
        target(body),
    )
    return ToolOutcome(
        _reply(target=TargetOut.model_validate(written)),
        _refs(habit_id=body.habit_id, effective_from=body.effective_from),
    )


class AnswerCheckInIn(ToolInput):
    habit_id: UUID
    # Any day of the period being answered.
    day: date
    answer: bool


async def _answer(context: ToolCallContext, body: AnswerCheckInIn) -> ToolOutcome:
    answered = await seasons.answer_check_in(
        context.sessions,
        context.actor,
        check_in_id=context.derived_id(),
        habit_id=body.habit_id,
        day=body.day,
        answer=body.answer,
    )
    return ToolOutcome(
        _reply(check_in=CheckInOut.model_validate(answered)),
        _refs(habit_id=body.habit_id, period_start=answered.period_start),
    )


class ClearCheckInIn(ToolInput):
    habit_id: UUID
    day: date


async def _clear(context: ToolCallContext, body: ClearCheckInIn) -> ToolOutcome:
    await seasons.clear_check_in(
        context.sessions, context.actor, body.habit_id, body.day
    )
    return ToolOutcome(_reply(), _refs(habit_id=body.habit_id, day=body.day))


SEASON_TOOLS: tuple[CatalogTool, ...] = (
    CatalogTool(
        "read_seasons",
        "Every season, newest first, which one is current, and each season's "
        "goals with their status as of the season's end date once it has "
        "passed, otherwise today (`as_of`). Body weight values are in kg.",
        "GET /api/seasons",
        ReadSeasonsIn,
        _read_seasons,
        writes=False,
    ),
    CatalogTool(
        "read_current_season",
        "The current season's goals, their systems and each system's habits, "
        "with each habit's target and check-in for the period holding `on` "
        "(today by default). Body weight thresholds are in kg.",
        "GET /api/seasons/current",
        ReadCurrentSeasonIn,
        _read_current,
        writes=False,
    ),
    CatalogTool(
        "read_season",
        "Another season's goals, systems and habits, as read_current_season.",
        "GET /api/seasons/{season_id}",
        ReadSeasonIn,
        _read_season,
        writes=False,
    ),
    CatalogTool(
        "create_season",
        "Start a season with a name, a start date and an optional end date; "
        "`current` also makes it the current season.",
        "POST /api/seasons",
        CreateSeasonIn,
        _create_season,
        writes=True,
        creates=True,
    ),
    CatalogTool(
        "edit_season",
        "Change a season's name or dates.",
        "PATCH /api/seasons/{season_id}",
        EditSeasonIn,
        _edit_season,
        writes=True,
    ),
    CatalogTool(
        "make_season_current",
        "Make a season the current one. Nothing ends and no entry moves.",
        "POST /api/seasons/{season_id}/make-current",
        MakeSeasonCurrentIn,
        _make_current,
        writes=True,
    ),
    CatalogTool(
        "add_goal",
        "Add a goal to a season with the systems serving it: every goal needs at "
        "least one. Give first_system to create a new one with it (give it an id "
        "to add habits to it in the same offer), system_ids for existing systems "
        "of the season, or both. An Achievement (kind reach) is met once; a State "
        "(kind keep) holds a number within its threshold over a window. It reads "
        "body weight (give load_unit kg or lb), goal values the person records "
        "(name the unit, such as min or cm), a personal record (exercise_id and "
        "reps, load_unit), or best_time: an achievement with direction at_most, "
        "distance_m in metres and the threshold in seconds, read from logged "
        "runs at least that long. An achievement counts only what is logged on "
        "or after started_on, the day it counts from (today by default). "
        "`between` is for states and needs threshold_high. Its kind, reading, "
        "distance, threshold and end date cannot change later.",
        "POST /api/goals",
        AddGoalIn,
        _add_goal,
        writes=True,
        creates=True,
    ),
    CatalogTool(
        "edit_goal",
        "Change a goal's title or identity line; nothing else can change.",
        "PATCH /api/goals/{goal_id}",
        EditGoalIn,
        _edit_goal,
        writes=True,
    ),
    CatalogTool(
        "remove_goal",
        "Remove a goal: it, each system serving only it and their habits end "
        "today; a system also serving another live goal goes on. Earlier periods "
        "still show them, and no entry or goal value is deleted.",
        "DELETE /api/goals/{goal_id}",
        RemoveGoalIn,
        _remove_goal,
        writes=True,
    ),
    CatalogTool(
        "add_system",
        "Add a system, a repeatable way of pursuing goals, serving one or more "
        "goals of one season (goal_ids).",
        "POST /api/systems",
        AddSystemIn,
        _add_system,
        writes=True,
        creates=True,
    ),
    CatalogTool(
        "edit_system",
        "Change a system's title or when-and-where line, or replace the goals it "
        "serves (goal_ids). Dropping a goal it is the last live system of is "
        "refused.",
        "PATCH /api/systems/{system_id}",
        EditSystemIn,
        _edit_system,
        writes=True,
    ),
    CatalogTool(
        "remove_system",
        "Remove a system and its habits from today. The last live system "
        "serving a live goal cannot be removed: add another system to that goal "
        "first, or remove the goal.",
        "DELETE /api/systems/{system_id}",
        RemoveSystemIn,
        _remove_system,
        writes=True,
    ),
    CatalogTool(
        "add_habit",
        "Add a habit to a system: a period (day or week) and one measure. A "
        "check_in has no matcher. A count matches training (optional "
        "activity_type), meals or reflections. An amount matches a nutrient "
        "(calories, protein, carbs, fat, fibre_g, sugar_g, saturated_fat_g, "
        "sodium_mg), a food_label, or a measurement_kind (steps, sleep). An "
        "optional target has a value and a direction (at_least, at_most, or "
        "about with a tolerance).",
        "POST /api/habits",
        AddHabitIn,
        _add_habit,
        writes=True,
        creates=True,
    ),
    CatalogTool(
        "edit_habit",
        "Change a habit's title or cue, or move it to another system of its season.",
        "PATCH /api/habits/{habit_id}",
        EditHabitIn,
        _edit_habit,
        writes=True,
    ),
    CatalogTool(
        "remove_habit",
        "Remove a habit from today; earlier periods still show it.",
        "DELETE /api/habits/{habit_id}",
        RemoveHabitIn,
        _remove_habit,
        writes=True,
    ),
    CatalogTool(
        "set_habit_target",
        "Set a habit's target from a date: every period whose last day is on or "
        "after it is judged by it. Leave value and direction out for no target.",
        "PUT /api/habits/{habit_id}/targets/{effective_from}",
        SetHabitTargetIn,
        _set_target,
        writes=True,
    ),
    CatalogTool(
        "answer_check_in",
        "Answer a check-in habit yes or no for the period holding `day`. "
        "Answering again replaces the answer.",
        "PUT /api/habits/{habit_id}/check-ins/{day}",
        AnswerCheckInIn,
        _answer,
        writes=True,
    ),
    CatalogTool(
        "clear_check_in",
        "Make a check-in unanswered again for the period holding `day`.",
        "DELETE /api/habits/{habit_id}/check-ins/{day}",
        ClearCheckInIn,
        _clear,
        writes=True,
    ),
)
