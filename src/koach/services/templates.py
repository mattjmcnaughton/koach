"""Workout templates and their set targets (T14, D3, TRN-3, TRN-4, TDD 5.6).

Every write is one transaction through `unit_of_work`, so it and its audit rows
commit together (ADR 0005). Templates are intentions, not records, so they have
no source and no estimate marks: the audit log says who wrote each row.

Repeat-safe (constitution 3.4):
- creating takes a client-chosen ID; repeating it with the same input returns
  the original, and with different input is a conflict;
- an edit sends the whole exercise and set list, which replaces the old rows.
  The same list again changes nothing, so it gives the same rows;
- removing soft-deletes, and removing again changes nothing.

Of two overlapping saves of one template's list, the later gets a conflict
from the unique live positions, and its retry replaces the list again, so the
later save still wins (D3). The template row is updated only after the list,
so the overlap is caught there.

Rules the database can't check, because they read the exercise (TDD 5.6):
each set target states the amount its exercise is measured by, and a
percentage load is only for an exercise measured by reps that is not
bodyweight plus added (`domain/set_targets.py`, T47). A save share-locks
the exercises it names, and `edit_exercise` update-locks one, so
`measured_by` can't change under a save; once a live set target names an
exercise, its `measured_by` is fixed (services/training.py).

Agents create, change and remove templates as the person can, through the
tool catalog (services/tools/templates.py, ADR 0008); the agent mode applies
there.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from koach.domain.percent_load import PercentLoad
from koach.domain.progression_rules import moves
from koach.domain.set_targets import LoadKind, SegmentLabel, SetTarget, problem
from koach.domain.training import (
    ActivityType,
    DistanceUnit,
    LoadUnit,
    SetType,
    metres,
)
from koach.errors import InvalidFieldError, NotFoundError
from koach.models.templates import (
    SetTargetRow,
    TemplateGoal,
    WorkoutExercise,
    WorkoutTemplate,
)
from koach.repositories import goal_links as links
from koach.repositories.base import ConflictError
from koach.repositories.progression_rules import ProgressionRuleRepository
from koach.repositories.templates import (
    SetTargetRepository,
    TemplateRepository,
    WorkoutExerciseRepository,
)
from koach.repositories.training import ExerciseRepository
from koach.services.entries import KEEP, _Keep
from koach.services.goal_links import (
    NO_GOALS,
    WorkoutGoals,
    check_goals,
    counts_toward,
    edit_workout_goals,
)
from koach.services.training import kilograms
from koach.services.training_maxes import DatedTarget, resolve_loads
from koach.services.unit_of_work import Actor, unit_of_work


@dataclass(frozen=True)
class ExerciseTargets:
    """An exercise of a template as given: the exercise and its set targets."""

    exercise_id: UUID
    sets: Sequence[SetTarget]


@dataclass(frozen=True)
class SavedExercise:
    row: WorkoutExercise
    sets: list[SetTargetRow]


@dataclass(frozen=True)
class Template:
    template: WorkoutTemplate
    exercises: list[SavedExercise]
    # Each percentage target's load as of today, by set target ID (TRN-7).
    loads: Mapping[UUID, PercentLoad]
    # The goals its workouts count toward by default, focus first (T72).
    goals: WorkoutGoals = NO_GOALS


def targets_on(saved: Sequence[SavedExercise], on: date | None) -> list[DatedTarget]:
    """A list's set targets with their exercise and date, for `resolve_loads`."""
    return [DatedTarget(e.row.exercise_id, s, on) for e in saved for s in e.sets]


async def _read(
    session: AsyncSession, user_id: UUID, templates: Sequence[WorkoutTemplate]
) -> list[Template]:
    lists = await template_lists(session, user_id, [t.id for t in templates])
    loads = await resolve_loads(
        session,
        user_id,
        [target for t in templates for target in targets_on(lists[t.id], None)],
    )
    goals = await links.workout_goals(
        session, user_id, TemplateGoal, [t.id for t in templates]
    )
    return [
        Template(t, lists[t.id], loads, counts_toward(t.focus_goal_id, goals[t.id]))
        for t in templates
    ]


def workout_name(name: str) -> str:
    if not name.strip():
        raise InvalidFieldError("name", "name the workout")
    return name.strip()


def target_in(
    *,
    set_type: SetType = "working",
    reps_min: int | None = None,
    reps_max: int | None = None,
    amrap: bool = False,
    duration_seconds: int | None = None,
    distance: tuple[Decimal, DistanceUnit] | None = None,
    load: tuple[Decimal, LoadUnit] | None = None,
    load_percent: Decimal | None = None,
    rest_seconds: int | None = None,
    pace: tuple[Decimal, Decimal, DistanceUnit] | None = None,
    label: SegmentLabel | None = None,
) -> SetTarget:
    """A set target as typed, with its units, in metric (D9); API and tools.

    A load is absolute, with its unit, or a percentage (TRN-7), not both. A
    pace is a range of seconds per `unit` (T73), stored per km.
    """
    if load is not None and load_percent is not None:
        raise InvalidFieldError("load_percent", "give a load or a percentage, not both")
    load_kind: LoadKind | None = None
    if load is not None:
        load_kind = "absolute"
    elif load_percent is not None:
        load_kind = "percent"
    return SetTarget(
        set_type=set_type,
        reps_min=reps_min,
        reps_max=reps_max,
        amrap=amrap,
        duration_seconds=duration_seconds,
        distance_m=None if distance is None else metres(*distance),
        load_kind=load_kind,
        load_kg=None if load is None else kilograms(*load),
        load_percent=load_percent,
        rest_seconds=rest_seconds,
        pace_min_s_per_km=None if pace is None else per_km(pace[0], pace[2]),
        pace_max_s_per_km=None if pace is None else per_km(pace[1], pace[2]),
        label=label,
    )


def per_km(seconds: Decimal, unit: DistanceUnit) -> Decimal:
    """A pace in seconds per `unit` as seconds per km, to a millionth (T73).

    Exact enough that it reads back in its unit to the same second, and short
    enough that a form can send it back as read.
    """
    return (seconds * 1000 / metres(Decimal(1), unit)).quantize(Decimal("0.000001"))


def _target(row: SetTargetRow) -> SetTarget:
    return SetTarget(
        set_type=row.set_type,
        reps_min=row.reps_min,
        reps_max=row.reps_max,
        amrap=row.amrap,
        duration_seconds=row.duration_seconds,
        distance_m=row.distance_m,
        load_kind=row.load_kind,
        load_kg=row.load_kg,
        load_percent=row.load_percent,
        rest_seconds=row.rest_seconds,
        pace_min_s_per_km=row.pace_min_s_per_km,
        pace_max_s_per_km=row.pace_max_s_per_km,
        label=row.label,
    )


def _signature(exercises: Sequence[ExerciseTargets]) -> list[tuple]:
    return [(e.exercise_id, list(e.sets)) for e in exercises]


def _saved_signature(saved: Sequence[SavedExercise]) -> list[tuple]:
    return _signature(targets_of(saved))


def same_list(saved: Sequence[SavedExercise], given: Sequence[ExerciseTargets]) -> bool:
    """Whether a saved list is exactly the given one, so a save changes nothing."""
    return _saved_signature(saved) == _signature(given)


def targets_of(saved: Sequence[SavedExercise]) -> list[ExerciseTargets]:
    """A saved list as given, for copying it to a plan (constitution 1.7)."""
    return [
        ExerciseTargets(e.row.exercise_id, [_target(s) for s in e.sets]) for e in saved
    ]


async def check_list(
    exercises: ExerciseRepository, given: Sequence[ExerciseTargets]
) -> None:
    """Each exercise is a live one of the User's, and each target fits it."""
    await exercises.lock_shared(sorted({e.exercise_id for e in given}))
    library = {e.id: e for e in await exercises.library()}
    for i, item in enumerate(given):
        exercise = library.get(item.exercise_id)
        if exercise is None:
            raise InvalidFieldError(
                f"exercises.{i}.exercise_id", "not an exercise in your library"
            )
        for j, target in enumerate(item.sets):
            if (
                why := problem(exercise.measured_by, exercise.load_convention, target)
            ) is not None:
                raise InvalidFieldError(
                    f"exercises.{i}.sets.{j}", f"{exercise.name}: {why}"
                )


async def write_list(
    session: AsyncSession,
    user_id: UUID,
    given: Sequence[ExerciseTargets],
    *,
    template_id: UUID | None = None,
    planned_workout_id: UUID | None = None,
) -> list[WorkoutExercise]:
    """Insert a template's or a planned workout's whole list, in order."""
    rows = [
        WorkoutExercise(
            id=uuid4(),
            user_id=user_id,
            template_id=template_id,
            planned_workout_id=planned_workout_id,
            position=position,
            exercise_id=item.exercise_id,
        )
        for position, item in enumerate(given)
    ]
    session.add_all(rows)
    # No ORM relationship orders the inserts, so the parents go first.
    await session.flush()
    for workout_exercise, item in zip(rows, given, strict=True):
        for set_position, t in enumerate(item.sets):
            session.add(
                SetTargetRow(
                    id=uuid4(),
                    user_id=user_id,
                    workout_exercise_id=workout_exercise.id,
                    position=set_position,
                    set_type=t.set_type,
                    reps_min=t.reps_min,
                    reps_max=t.reps_max,
                    amrap=t.amrap,
                    duration_seconds=t.duration_seconds,
                    distance_m=t.distance_m,
                    load_kind=t.load_kind,
                    load_kg=t.load_kg,
                    load_percent=t.load_percent,
                    rest_seconds=t.rest_seconds,
                    pace_min_s_per_km=t.pace_min_s_per_km,
                    pace_max_s_per_km=t.pace_max_s_per_km,
                    label=t.label,
                )
            )
    await session.flush()
    return rows


async def template_lists(
    session: AsyncSession, user_id: UUID, template_ids: Sequence[UUID]
) -> dict[UUID, list[SavedExercise]]:
    """Each template's live list in two queries, whatever the number (no N+1)."""
    rows = await WorkoutExerciseRepository(session, user_id).for_templates(template_ids)
    return await _with_sets(session, user_id, rows)


async def planned_lists(
    session: AsyncSession, user_id: UUID, workout_ids: Sequence[UUID]
) -> dict[UUID, list[SavedExercise]]:
    """Each planned workout's live list in two queries, whatever the number."""
    rows = await WorkoutExerciseRepository(session, user_id).for_planned_workouts(
        workout_ids
    )
    return await _with_sets(session, user_id, rows)


async def _with_sets(
    session: AsyncSession, user_id: UUID, rows: dict[UUID, list[WorkoutExercise]]
) -> dict[UUID, list[SavedExercise]]:
    sets = await SetTargetRepository(session, user_id).for_workout_exercises(
        [row.id for found in rows.values() for row in found]
    )
    return {
        template_id: [SavedExercise(row, sets[row.id]) for row in found]
        for template_id, found in rows.items()
    }


async def list_templates(
    sessions: async_sessionmaker[AsyncSession], user_id: UUID
) -> list[Template]:
    """The User's live templates by name, each with its exercises and sets."""
    async with sessions() as session:
        templates = await TemplateRepository(session, user_id).all()
        return await _read(session, user_id, templates)


async def get_template(
    sessions: async_sessionmaker[AsyncSession], user_id: UUID, template_id: UUID
) -> Template:
    async with sessions() as session:
        template = await TemplateRepository(session, user_id).get(template_id)
        if template is None:
            raise NotFoundError()
        return (await _read(session, user_id, [template]))[0]


async def create_template(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    *,
    template_id: UUID,
    name: str,
    activity_type: ActivityType,
    exercises: Sequence[ExerciseTargets] = (),
    focus_goal_id: UUID | None = None,
    goal_ids: Sequence[UUID] = (),
) -> Template:
    """Create a template with its whole exercise and set list (TRN-3), and the
    goals its workouts count toward, its focus among them (T72)."""
    goals = counts_toward(focus_goal_id, goal_ids)
    async with unit_of_work(actor, sessions) as session:
        await check_list(ExerciseRepository(session, actor.user_id), exercises)
        templates = TemplateRepository(session, actor.user_id)
        repeat = await templates.get(template_id)
        if repeat is None:
            await check_goals(session, actor.user_id, goals)
        template = await templates.create(
            template_id,
            name=workout_name(name),
            activity_type=activity_type,
            focus_goal_id=goals.focus_goal_id,
        )
        if repeat is None:
            await write_list(session, actor.user_id, exercises, template_id=template_id)
            await links.write_workout_goals(
                session, actor.user_id, TemplateGoal, template_id, goals.goal_ids
            )
        found = (await template_lists(session, actor.user_id, [template_id]))[
            template_id
        ]
        if repeat is not None and not same_list(found, exercises):
            raise ConflictError(f"{template_id} already exists with other targets")
        if repeat is not None:
            saved = await links.workout_goals(
                session, actor.user_id, TemplateGoal, [template_id]
            )
            if counts_toward(template.focus_goal_id, saved[template_id]) != goals:
                raise ConflictError(f"{template_id} already exists with other goals")
        return (await _read(session, actor.user_id, [template]))[0]


async def edit_template(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    template_id: UUID,
    *,
    name: str | None = None,
    activity_type: ActivityType | None = None,
    exercises: Sequence[ExerciseTargets] | None = None,
    focus_goal_id: UUID | None | _Keep = KEEP,
    goal_ids: Sequence[UUID] | None = None,
) -> Template:
    """Set what is given; `exercises`, when given, replaces the whole list.

    `goal_ids` replaces the goals it counts toward and `focus_goal_id` sets its
    focus, None clearing it (T72). Plans made from the template keep their
    own copy (TRN-4, constitution 1.7).
    """
    async with unit_of_work(actor, sessions) as session:
        templates = TemplateRepository(session, actor.user_id)
        template = await templates.get(template_id)
        if template is None:
            raise NotFoundError()
        if goal_ids is not None or not isinstance(focus_goal_id, _Keep):
            # Locked: overlapping goal edits, and planning from it, take turns.
            template = await templates.locked(template_id)
            if template is None:
                raise NotFoundError()
            goals = await edit_workout_goals(
                session,
                actor.user_id,
                TemplateGoal,
                template_id,
                template.focus_goal_id,
                focus_goal_id=focus_goal_id,
                goal_ids=goal_ids,
            )
            if goals is not None and goals.focus_goal_id != template.focus_goal_id:
                await templates.update(template_id, focus_goal_id=goals.focus_goal_id)
        if exercises is not None:
            await check_list(ExerciseRepository(session, actor.user_id), exercises)
            current = (await template_lists(session, actor.user_id, [template_id]))[
                template_id
            ]
            if not same_list(current, exercises):
                # The old rows first, then the new: an overlapping save of
                # this list meets a live position and conflicts (D3).
                removed = await _remove_list(session, actor.user_id, template_id)
                # An overlapping save removed them first: conflict, even when
                # this list is empty and so meets no live position.
                if len(removed) != len(current):
                    raise ConflictError(f"{template_id} changed during this save")
                written = await write_list(
                    session, actor.user_id, exercises, template_id=template_id
                )
                # Each rule follows its exercise to the new list (T50).
                await ProgressionRuleRepository(session, actor.user_id).move(
                    moves(
                        [(e.row.id, e.row.exercise_id) for e in current],
                        [(w.id, w.exercise_id) for w in written],
                    )
                )
        changes: dict[str, object] = {}
        if name is not None and workout_name(name) != template.name:
            changes["name"] = workout_name(name)
        if activity_type is not None and activity_type != template.activity_type:
            changes["activity_type"] = activity_type
        if changes:
            await templates.update(template_id, **changes)
        return (await _read(session, actor.user_id, [template]))[0]


async def remove_template(
    sessions: async_sessionmaker[AsyncSession], actor: Actor, template_id: UUID
) -> None:
    """Remove a template with its list; plans keep their copy. Repeat-safe.

    The list goes too, so a removed template no longer fixes how its
    exercises are measured, and so do the progression rules on its exercises.
    """
    async with unit_of_work(actor, sessions) as session:
        templates = TemplateRepository(session, actor.user_id)
        if await templates.get(template_id) is not None:
            removed = await _remove_list(session, actor.user_id, template_id)
            await ProgressionRuleRepository(session, actor.user_id).remove_for(removed)
            await templates.soft_delete(template_id)


async def _remove_list(
    session: AsyncSession, user_id: UUID, template_id: UUID
) -> list[UUID]:
    """Soft-delete a template's live exercises and their set targets."""
    removed = await WorkoutExerciseRepository(
        session, user_id
    ).soft_delete_for_template(template_id)
    await SetTargetRepository(session, user_id).soft_delete_for(removed)
    return removed
