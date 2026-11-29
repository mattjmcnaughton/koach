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
each set target states the amount its exercise is measured by, and R1 refuses
percentage loads (`domain/set_targets.py`). A save share-locks the exercises it
names, and `edit_exercise` update-locks one, so `measured_by` can't change
under a save; once a live set target names an exercise, its `measured_by` is
fixed (services/training.py).

Agents create, change and remove templates as the person can, through the
tool catalog (services/tools/templates.py, ADR 0008); the agent mode applies
there.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from koach.domain.set_targets import SetTarget, problem
from koach.domain.training import (
    ActivityType,
    DistanceUnit,
    LoadUnit,
    SetType,
    metres,
)
from koach.errors import AppError, ErrorDetail, NotFoundError
from koach.models.templates import SetTargetRow, WorkoutExercise, WorkoutTemplate
from koach.repositories.base import ConflictError
from koach.repositories.templates import (
    SetTargetRepository,
    TemplateRepository,
    WorkoutExerciseRepository,
)
from koach.repositories.training import ExerciseRepository
from koach.services.training import kilograms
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


def _name(name: str) -> str:
    if not name.strip():
        raise InvalidTargetError("name", "name the workout")
    return name.strip()


class InvalidTargetError(AppError):
    status_code = 422
    code = "validation_failed"

    def __init__(self, field: str, problem: str) -> None:
        super().__init__(
            "The request is not valid.", [ErrorDetail(field=field, problem=problem)]
        )


def target_in(
    *,
    set_type: SetType = "working",
    reps_min: int | None = None,
    reps_max: int | None = None,
    amrap: bool = False,
    duration_seconds: int | None = None,
    distance: tuple[Decimal, DistanceUnit] | None = None,
    load: tuple[Decimal, LoadUnit] | None = None,
    rest_seconds: int | None = None,
) -> SetTarget:
    """A set target as typed, with its units, in metric (D9); API and tools.

    Only absolute loads in R1; R2 (TRN-7) adds a percentage here.
    """
    return SetTarget(
        set_type=set_type,
        reps_min=reps_min,
        reps_max=reps_max,
        amrap=amrap,
        duration_seconds=duration_seconds,
        distance_m=None if distance is None else metres(*distance),
        load_kind=None if load is None else "absolute",
        load_kg=None if load is None else kilograms(*load),
        rest_seconds=rest_seconds,
    )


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
    )


def _signature(exercises: Sequence[ExerciseTargets]) -> list[tuple]:
    return [(e.exercise_id, list(e.sets)) for e in exercises]


def _saved_signature(saved: Sequence[SavedExercise]) -> list[tuple]:
    return [(e.row.exercise_id, [_target(s) for s in e.sets]) for e in saved]


async def _check(
    exercises: ExerciseRepository, given: Sequence[ExerciseTargets]
) -> None:
    """Each exercise is a live one of the User's, and each target fits it."""
    await exercises.lock_shared(sorted({e.exercise_id for e in given}))
    library = {e.id: e for e in await exercises.library()}
    for i, item in enumerate(given):
        exercise = library.get(item.exercise_id)
        if exercise is None:
            raise InvalidTargetError(
                f"exercises.{i}.exercise_id", "not an exercise in your library"
            )
        for j, target in enumerate(item.sets):
            if (why := problem(exercise.measured_by, target)) is not None:
                raise InvalidTargetError(
                    f"exercises.{i}.sets.{j}", f"{exercise.name}: {why}"
                )


async def _write(
    session: AsyncSession,
    user_id: UUID,
    template_id: UUID,
    given: Sequence[ExerciseTargets],
) -> None:
    rows = [
        WorkoutExercise(
            id=uuid4(),
            user_id=user_id,
            template_id=template_id,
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
                )
            )
    await session.flush()


async def _exercises_of(
    session: AsyncSession, user_id: UUID, template_ids: Sequence[UUID]
) -> dict[UUID, list[SavedExercise]]:
    """Each template's live list in two queries, whatever the number (no N+1)."""
    rows = await WorkoutExerciseRepository(session, user_id).for_templates(template_ids)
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
        lists = await _exercises_of(session, user_id, [t.id for t in templates])
    return [Template(t, lists[t.id]) for t in templates]


async def get_template(
    sessions: async_sessionmaker[AsyncSession], user_id: UUID, template_id: UUID
) -> Template:
    async with sessions() as session:
        template = await TemplateRepository(session, user_id).get(template_id)
        if template is None:
            raise NotFoundError()
        lists = await _exercises_of(session, user_id, [template_id])
    return Template(template, lists[template_id])


async def create_template(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    *,
    template_id: UUID,
    name: str,
    activity_type: ActivityType,
    exercises: Sequence[ExerciseTargets] = (),
) -> Template:
    """Create a template with its whole exercise and set list (TRN-3)."""
    async with unit_of_work(actor, sessions) as session:
        await _check(ExerciseRepository(session, actor.user_id), exercises)
        templates = TemplateRepository(session, actor.user_id)
        repeat = await templates.get(template_id)
        template = await templates.create(
            template_id, name=_name(name), activity_type=activity_type
        )
        if repeat is None:
            await _write(session, actor.user_id, template_id, exercises)
        found = (await _exercises_of(session, actor.user_id, [template_id]))[
            template_id
        ]
        if repeat is not None and _saved_signature(found) != _signature(exercises):
            raise ConflictError(f"{template_id} already exists with other targets")
    return Template(template, found)


async def edit_template(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    template_id: UUID,
    *,
    name: str | None = None,
    activity_type: ActivityType | None = None,
    exercises: Sequence[ExerciseTargets] | None = None,
) -> Template:
    """Set what is given; `exercises`, when given, replaces the whole list.

    Plans made from the template keep their own copy (TRN-4, constitution 1.7).
    """
    async with unit_of_work(actor, sessions) as session:
        templates = TemplateRepository(session, actor.user_id)
        template = await templates.get(template_id)
        if template is None:
            raise NotFoundError()
        if exercises is not None:
            await _check(ExerciseRepository(session, actor.user_id), exercises)
            current = (await _exercises_of(session, actor.user_id, [template_id]))[
                template_id
            ]
            if _saved_signature(current) != _signature(exercises):
                # The old rows first, then the new: an overlapping save of
                # this list meets a live position and conflicts (D3).
                removed = await _remove_list(session, actor.user_id, template_id)
                # An overlapping save removed them first: conflict, even when
                # this list is empty and so meets no live position.
                if len(removed) != len(current):
                    raise ConflictError(f"{template_id} changed during this save")
                await _write(session, actor.user_id, template_id, exercises)
        changes: dict[str, object] = {}
        if name is not None and _name(name) != template.name:
            changes["name"] = _name(name)
        if activity_type is not None and activity_type != template.activity_type:
            changes["activity_type"] = activity_type
        if changes:
            await templates.update(template_id, **changes)
        found = (await _exercises_of(session, actor.user_id, [template_id]))[
            template_id
        ]
    return Template(template, found)


async def remove_template(
    sessions: async_sessionmaker[AsyncSession], actor: Actor, template_id: UUID
) -> None:
    """Remove a template with its list; plans keep their copy. Repeat-safe.

    The list goes too, so a removed template no longer fixes how its
    exercises are measured.
    """
    async with unit_of_work(actor, sessions) as session:
        templates = TemplateRepository(session, actor.user_id)
        if await templates.get(template_id) is not None:
            await _remove_list(session, actor.user_id, template_id)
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
