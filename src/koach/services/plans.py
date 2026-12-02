"""Plan items: planned workouts and planned rest (T15, PLAN-1 to PLAN-7, TDD 5.5).

A plan item is an intention on a date: a planned workout, with its activity
type, name and targets, or planned rest, which is stored explicitly and is
not the same as a date with nothing planned (constitution 1.3). Both take an
outcome (services/outcomes.py).

Every write is one transaction through `unit_of_work`, so it and its audit rows
commit together (ADR 0005). Repeat-safe (constitution 3.4):
- planning takes a client-chosen ID; repeating it returns the original, and
  the same ID with other input is a conflict. A date has one live planned
  rest, so planning rest where it is already planned returns that rest;
- revising sets what is given, and `exercises` replaces the whole list, as a
  template's does (D3): the same list again changes nothing;
- removing soft-deletes; removing again changes nothing.

Planning from a template copies the template's exercises and set targets into
rows the planned workout owns, so a later template edit leaves the plan alone
(constitution 1.7), and keeps `template_id` for R2's "this and later weeks".
Only an unrecorded plan item can be revised or removed: one with an outcome
keeps what it intended (1.2). Each write locks the plan item FOR UPDATE, as an
outcome does, so a revision can't race an outcome.

A date that is an off day takes no plan items (PLAN-1, TDD R2 5.2): planning
a workout or rest on it, or moving a workout to it, is `409 off_day`. Each
takes the User's advisory lock on that date before it checks, as setting an
off day does (services/off_days.py), so the two never both succeed (D26).

Agents plan, revise and remove as the person can, through the tool catalog
(services/tools/plans.py, ADR 0008); the agent mode applies there.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, time
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from koach.domain.percent_load import PercentLoad
from koach.domain.plans import OutcomeKind
from koach.domain.training import ActivityType
from koach.errors import AppError, InvalidFieldError, NotFoundError
from koach.models.entries import Entry
from koach.models.plans import Outcome, PlanItem, PlannedWorkout, PlannedWorkoutGoal
from koach.models.templates import WorkoutTemplate
from koach.repositories import goal_links as links
from koach.repositories.base import ConflictError
from koach.repositories.off_days import OffDayRepository
from koach.repositories.plans import (
    OutcomeRepository,
    PlanItemRepository,
    PlannedWorkoutRepository,
)
from koach.repositories.programs import ProgramRepository, ProgramRunRepository
from koach.repositories.templates import (
    SetTargetRepository,
    TemplateRepository,
    WorkoutExerciseRepository,
)
from koach.repositories.training import ExerciseRepository
from koach.services import outcomes
from koach.services.entries import KEEP, _Keep
from koach.services.goal_links import (
    NO_GOALS,
    WorkoutGoals,
    check_goals,
    counts_toward,
    edit_workout_goals,
    template_defaults,
)
from koach.services.outcomes import PlanItemRecordedError, unrecorded
from koach.services.templates import (
    ExerciseTargets,
    SavedExercise,
    check_list,
    planned_lists,
    same_list,
    targets_of,
    targets_on,
    template_lists,
    workout_name,
    write_list,
)
from koach.services.training_maxes import resolve_loads
from koach.services.unit_of_work import Actor, unit_of_work


@dataclass(frozen=True)
class Plan:
    """A plan item as read: its workout and list, and its current outcome.

    `entry` is the outcome's live entry, so a plan item done on another date
    shows when it was done (PLAN-6).
    """

    item: PlanItem
    workout: PlannedWorkout | None
    exercises: list[SavedExercise]
    outcome: Outcome | None
    entry: Entry | None
    # Each percentage target's load for the workout's date (TRN-7), by set
    # target ID; resolved on every read, never stored (constitution 1.7).
    loads: Mapping[UUID, PercentLoad]
    # The program run that planned it and its week (T48), shown "Strength
    # block · week 4"; it stays when the program is removed (Q17 default).
    program: "ProgramMark | None" = None
    # The goals it counts toward, focus first (T72).
    goals: WorkoutGoals = NO_GOALS


@dataclass(frozen=True)
class ProgramMark:
    run_id: UUID
    program_id: UUID
    name: str
    week: int


class NotAPlannedWorkoutError(AppError):
    status_code = 409
    code = "not_a_planned_workout"

    def __init__(self) -> None:
        super().__init__("This plan item is planned rest, not a workout.")


class OffDayError(AppError):
    status_code = 409
    code = "off_day"

    def __init__(self) -> None:
        super().__init__(
            "This date is an off day, so nothing can be planned on it. Clear the"
            " off day first."
        )


async def not_off_day(session: AsyncSession, user_id: UUID, day: date) -> None:
    """Take the User's lock on `day`, then refuse it if it is an off day."""
    off_days = OffDayRepository(session, user_id)
    await off_days.lock_date(day)
    if await off_days.on(day) is not None:
        raise OffDayError()


async def read_plans(
    session: AsyncSession, user_id: UUID, items: Sequence[PlanItem]
) -> list[Plan]:
    """Plan items with their workouts, lists, outcomes and percentage loads.

    Four queries for any number, and three more when a target is a percentage.
    """
    ids = [item.id for item in items]
    workouts = await PlannedWorkoutRepository(session, user_id).for_items(ids)
    lists = await planned_lists(session, user_id, list(workouts))
    recorded = await OutcomeRepository(session, user_id).for_items(ids)
    loads = await resolve_loads(
        session,
        user_id,
        [
            target
            for item in items
            for target in targets_on(lists.get(item.id, []), item.local_date)
        ],
    )
    marks = await _program_marks(session, user_id, list(workouts.values()))
    goals = await links.workout_goals(
        session, user_id, PlannedWorkoutGoal, list(workouts)
    )
    return [
        Plan(
            item,
            workouts.get(item.id),
            lists.get(item.id, []),
            *recorded.get(item.id, (None, None)),
            loads,
            marks.get(item.id),
            NO_GOALS
            if item.id not in workouts
            else counts_toward(workouts[item.id].focus_goal_id, goals[item.id]),
        )
        for item in items
    ]


async def _program_marks(
    session: AsyncSession, user_id: UUID, workouts: Sequence[PlannedWorkout]
) -> dict[UUID, ProgramMark]:
    """Each run's workout with its program's name and week; two queries."""
    runs = [w.program_run_id for w in workouts if w.program_run_id is not None]
    if not runs:
        return {}
    programs = await ProgramRunRepository(session, user_id).program_of(runs)
    names = await ProgramRepository(session, user_id).names(
        list(set(programs.values()))
    )
    marks = {}
    for w in workouts:
        if w.program_run_id is None or w.program_week is None:
            continue
        program_id = programs[w.program_run_id]
        marks[w.id] = ProgramMark(
            w.program_run_id, program_id, names[program_id], w.program_week
        )
    return marks


async def _one(session: AsyncSession, user_id: UUID, item_id: UUID) -> Plan:
    item = await PlanItemRepository(session, user_id).get(item_id)
    if item is None:
        raise NotFoundError()
    return (await read_plans(session, user_id, [item]))[0]


async def list_plan_items(
    sessions: async_sessionmaker[AsyncSession], user_id: UUID, start: date, end: date
) -> list[Plan]:
    """The User's live plan items dated `start` to `end`, by date."""
    async with sessions() as session:
        items = await PlanItemRepository(session, user_id).between(start, end)
        return await read_plans(session, user_id, items)


async def get_plan_item(
    sessions: async_sessionmaker[AsyncSession], user_id: UUID, item_id: UUID
) -> Plan:
    async with sessions() as session:
        return await _one(session, user_id, item_id)


async def plan_workout(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    *,
    plan_item_id: UUID,
    local_date: date,
    local_time: time | None = None,
    template_id: UUID | None = None,
    name: str | None = None,
    activity_type: ActivityType | None = None,
    exercises: Sequence[ExerciseTargets] | None = None,
    focus_goal_id: UUID | None = None,
    goal_ids: Sequence[UUID] | None = None,
) -> Plan:
    """Plan a workout on a date, from a template or as given (PLAN-1).

    From a template, the workout takes the template's activity type and a copy
    of its list, and its name unless one is given. Otherwise it needs a name
    and an activity type, and its list is optional. Its goals and focus (T72)
    are copied from the template unless given.
    """
    given_goals = (
        None
        if goal_ids is None and focus_goal_id is None
        else counts_toward(focus_goal_id, goal_ids or ())
    )
    async with unit_of_work(actor, sessions) as session:
        if template_id is not None and (
            activity_type is not None or exercises is not None
        ):
            raise InvalidFieldError(
                "template_id",
                "a workout planned from a template takes its activity and"
                " targets; revise it once planned",
            )
        if template_id is None and (name is None or activity_type is None):
            raise InvalidFieldError(
                "template_id", "plan from a template, or give a name and activity"
            )
        items = PlanItemRepository(session, actor.user_id)
        workouts = PlannedWorkoutRepository(session, actor.user_id)
        if await items.ever(plan_item_id) is not None:
            # A repeat: the original, even if its template changed since.
            item = await items.create(
                plan_item_id,
                kind="workout",
                local_date=local_date,
                local_time=local_time,
            )
            workout = await workouts.get(plan_item_id)
            if workout is None or (
                template_id != workout.template_id
                or (name is not None and workout_name(name) != workout.name)
                or (activity_type not in (None, workout.activity_type))
            ):
                raise ConflictError(f"{plan_item_id} already exists with other input")
            if exercises is not None:
                found = await planned_lists(session, actor.user_id, [plan_item_id])
                if not same_list(found[plan_item_id], exercises):
                    raise ConflictError(f"{plan_item_id} already has other targets")
            planned = await _one(session, actor.user_id, plan_item_id)
            if given_goals is not None and planned.goals != given_goals:
                raise ConflictError(f"{plan_item_id} already has other goals")
            return planned
        if given_goals is not None:
            await check_goals(session, actor.user_id, given_goals)
        await not_off_day(session, actor.user_id, local_date)
        if template_id is not None:
            template = await TemplateRepository(session, actor.user_id).get(template_id)
            if template is None:
                raise InvalidFieldError("template_id", "not a template of yours")
            await plan_from_template(
                session,
                actor.user_id,
                plan_item_id=plan_item_id,
                local_date=local_date,
                local_time=local_time,
                template=template,
                name=name,
                goals=given_goals,
            )
            return await _one(session, actor.user_id, plan_item_id)
        item = await items.create(
            plan_item_id, kind="workout", local_date=local_date, local_time=local_time
        )
        assert name is not None and activity_type is not None
        given = list(exercises or ())
        await check_list(ExerciseRepository(session, actor.user_id), given)
        goals = given_goals or NO_GOALS
        await workouts.create(
            plan_item_id,
            name=workout_name(name),
            activity_type=activity_type,
            template_id=template_id,
            focus_goal_id=goals.focus_goal_id,
        )
        await write_list(session, actor.user_id, given, planned_workout_id=item.id)
        await links.write_workout_goals(
            session, actor.user_id, PlannedWorkoutGoal, plan_item_id, goals.goal_ids
        )
        return await _one(session, actor.user_id, plan_item_id)


async def plan_from_template(
    session: AsyncSession,
    user_id: UUID,
    *,
    plan_item_id: UUID,
    local_date: date,
    template: WorkoutTemplate,
    local_time: time | None = None,
    name: str | None = None,
    program_run_id: UUID | None = None,
    program_week: int | None = None,
    goals: WorkoutGoals | None = None,
) -> None:
    """Plan a workout from a live template, copying its list now (1.7).

    Its goals and focus are the template's, copied too, unless `goals` gives
    them (T72). The caller has checked the date is not an off day, under its
    lock, and any `goals`. A program run passes its run and week (T48, TDD R2
    5.5).
    """
    # Copied in this transaction: the template as it is now (1.7).
    listed = await template_lists(session, user_id, [template.id])
    exercises = targets_of(listed[template.id])
    if goals is None:
        # Share-locked, so a goal edit can't land between its focus and list.
        locked = await TemplateRepository(session, user_id).live_locked([template.id])
        focus = locked[template.id].focus_goal_id if template.id in locked else None
        goals = await template_defaults(session, user_id, template.id, focus)
    await PlanItemRepository(session, user_id).create(
        plan_item_id, kind="workout", local_date=local_date, local_time=local_time
    )
    await check_list(ExerciseRepository(session, user_id), exercises)
    await PlannedWorkoutRepository(session, user_id).create(
        plan_item_id,
        name=workout_name(name or template.name),
        activity_type=template.activity_type,
        template_id=template.id,
        program_run_id=program_run_id,
        program_week=program_week,
        focus_goal_id=goals.focus_goal_id,
    )
    await write_list(session, user_id, exercises, planned_workout_id=plan_item_id)
    await links.write_workout_goals(
        session, user_id, PlannedWorkoutGoal, plan_item_id, goals.goal_ids
    )


async def plan_rest(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    *,
    plan_item_id: UUID,
    local_date: date,
) -> Plan:
    """Plan rest on a date (PLAN-7); a date already resting returns that rest."""
    async with unit_of_work(actor, sessions) as session:
        items = PlanItemRepository(session, actor.user_id)
        if await items.get(plan_item_id) is None:  # not a repeat
            await not_off_day(session, actor.user_id, local_date)
        current = await items.rest_on(local_date)
        if current is not None and current.id != plan_item_id:
            return await _one(session, actor.user_id, current.id)
        # Two Rest day taps at once: the unique rest index refuses the later
        # (409), and its retry finds the first.
        await items.create(
            plan_item_id, kind="rest", local_date=local_date, local_time=None
        )
        return await _one(session, actor.user_id, plan_item_id)


async def revise_planned_workout(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    item_id: UUID,
    *,
    local_date: date | _Keep = KEEP,
    local_time: time | None | _Keep = KEEP,
    name: str | None = None,
    activity_type: ActivityType | None = None,
    exercises: Sequence[ExerciseTargets] | None = None,
    focus_goal_id: UUID | None | _Keep = KEEP,
    goal_ids: Sequence[UUID] | None = None,
) -> Plan:
    """Revise an unrecorded planned workout: move it, rename it, replace its list.

    `exercises` replaces the whole exercise and set list, as a template's does
    (D3); the same list again changes nothing. `goal_ids` replaces the goals it
    counts toward and `focus_goal_id` sets its focus, None clearing it (T72).
    """
    async with unit_of_work(actor, sessions) as session:
        if isinstance(local_date, date):
            # The date's lock before the plan item's, as setting an off day.
            await not_off_day(session, actor.user_id, local_date)
        item = await unrecorded(session, actor.user_id, item_id)
        if item.kind != "workout":
            raise NotAPlannedWorkoutError()
        workouts = PlannedWorkoutRepository(session, actor.user_id)
        workout = await workouts.get(item_id)
        assert workout is not None
        moves = {
            key: value
            for key, value in (("local_date", local_date), ("local_time", local_time))
            if value is not KEEP and getattr(item, key) != value
        }
        if moves:
            await PlanItemRepository(session, actor.user_id).update(item_id, **moves)
        changes: dict[str, object] = {}
        if name is not None and workout_name(name) != workout.name:
            changes["name"] = workout_name(name)
        if activity_type is not None and activity_type != workout.activity_type:
            changes["activity_type"] = activity_type
        if changes:
            await workouts.update(item_id, **changes)
        if exercises is not None:
            await check_list(ExerciseRepository(session, actor.user_id), exercises)
            await replace_list(session, actor.user_id, item_id, exercises)
        goals = await edit_workout_goals(
            session,
            actor.user_id,
            PlannedWorkoutGoal,
            item_id,
            workout.focus_goal_id,
            focus_goal_id=focus_goal_id,
            goal_ids=goal_ids,
        )
        if goals is not None and goals.focus_goal_id != workout.focus_goal_id:
            await workouts.update(item_id, focus_goal_id=goals.focus_goal_id)
        return await _one(session, actor.user_id, item_id)


async def replace_list(
    session: AsyncSession,
    user_id: UUID,
    item_id: UUID,
    exercises: Sequence[ExerciseTargets],
) -> None:
    """Replace a locked, unrecorded planned workout's whole list (D3).

    The same list again changes nothing. The caller has checked the list.
    """
    current = (await planned_lists(session, user_id, [item_id]))[item_id]
    if not same_list(current, exercises):
        removed = await _remove_list(session, user_id, item_id)
        # Item is locked, so no overlapping save can have removed them.
        assert len(removed) == len(current)
        await write_list(session, user_id, exercises, planned_workout_id=item_id)


async def _remove_list(
    session: AsyncSession, user_id: UUID, workout_id: UUID
) -> list[UUID]:
    removed = await WorkoutExerciseRepository(
        session, user_id
    ).soft_delete_for_planned_workout(workout_id)
    await SetTargetRepository(session, user_id).soft_delete_for(removed)
    return removed


async def remove_plan_item(
    sessions: async_sessionmaker[AsyncSession], actor: Actor, item_id: UUID
) -> None:
    """Remove an unrecorded plan item; removing again changes nothing.

    One with an outcome stays: clear the outcome first (constitution 1.2). A
    workout's list goes with it, so it no longer fixes how its exercises are
    measured.
    """
    async with unit_of_work(actor, sessions) as session:
        items = PlanItemRepository(session, actor.user_id)
        item = await items.locked(item_id)
        if item is None:
            return
        if await OutcomeRepository(session, actor.user_id).current(item_id):
            raise PlanItemRecordedError()
        await remove_item(session, actor.user_id, item)


async def remove_item(session: AsyncSession, user_id: UUID, item: PlanItem) -> None:
    """Soft-delete a locked, unrecorded plan item and a workout's list with it."""
    if item.kind == "workout":
        await _remove_list(session, user_id, item.id)
    await PlanItemRepository(session, user_id).soft_delete(item.id)


async def record_outcome(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    item_id: UUID,
    *,
    outcome: OutcomeKind,
    reason: str | None = None,
    entry_id: UUID | None = None,
) -> Plan:
    """Record or change a plan item's outcome (PLAN-2); see services/outcomes.py."""
    async with unit_of_work(actor, sessions) as session:
        await outcomes.set_outcome(
            session, actor, item_id, outcome=outcome, reason=reason, entry_id=entry_id
        )
        return await _one(session, actor.user_id, item_id)


async def clear_outcome(
    sessions: async_sessionmaker[AsyncSession], actor: Actor, item_id: UUID
) -> Plan:
    """Make a plan item unrecorded again; any entry stays in the log."""
    async with unit_of_work(actor, sessions) as session:
        await outcomes.clear_outcome(session, actor, item_id)
        return await _one(session, actor.user_id, item_id)
