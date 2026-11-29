"""Training maxes and percentage loads (T47, TRN-3, TRN-7, TRN-7a, TDD R2 5.4).

A training max is the person's own number for an exercise from a date, never
an estimate (constitution 1.6). An agent sets one only at the person's request,
with the number they state; the agent mode applies in the catalog. Only an
exercise measured by reps takes one.

Repeat-safe (constitution 3.4): setting a date's training max replaces that
date's row, so a repeat sets the same value and writes nothing; clearing
soft-deletes it, and clearing again changes nothing. Its ID derives from the
exercise and the date.

A write share-locks the exercise and `edit_exercise` update-locks it, so how it
is measured can't change under a write; once it has a training max it is fixed
(services/training.py).

`resolve_loads` resolves the percentage set targets of templates and planned
workouts on every read (domain/percent_load.py). Nothing resolved is stored, so
a later training max never changes how an earlier planned workout reads (1.7).
"""

import uuid
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from koach.domain.dates import local_date
from koach.domain.percent_load import PercentLoad, resolve, window
from koach.domain.personal_records import DatedSet
from koach.domain.training import SetValues
from koach.errors import InvalidFieldError, NotFoundError
from koach.models.templates import SetTargetRow
from koach.models.training_maxes import TrainingMax
from koach.repositories.profiles import ProfileRepository
from koach.repositories.training import ExerciseRepository, RecordedSetRepository
from koach.repositories.training_maxes import TrainingMaxRepository
from koach.services import seasons
from koach.services.unit_of_work import Actor, unit_of_work


def _row_id(exercise_id: UUID, effective_from: date) -> UUID:
    """One row per exercise and date, so setting a date again updates it."""
    return uuid.uuid5(exercise_id, f"training-max/{effective_from.isoformat()}")


@dataclass(frozen=True)
class DatedTarget:
    """A set target of a template (no date: today) or of a workout on `on`."""

    exercise_id: UUID
    target: SetTargetRow
    on: date | None


async def _reps_exercise(
    session: AsyncSession, user_id: UUID, exercise_id: UUID
) -> None:
    exercise = await ExerciseRepository(session, user_id).locked(exercise_id)
    if exercise is None:
        raise NotFoundError()
    if exercise.measured_by != "reps":
        raise InvalidFieldError(
            "exercise_id",
            f"{exercise.name} is measured by {exercise.measured_by}; only an"
            " exercise measured by reps takes a training max",
        )


async def list_training_maxes(
    sessions: async_sessionmaker[AsyncSession], user_id: UUID, exercise_id: UUID
) -> Sequence[TrainingMax]:
    """An exercise's live training maxes, by date."""
    async with sessions() as session:
        if await ExerciseRepository(session, user_id).get(exercise_id) is None:
            raise NotFoundError()
        return await TrainingMaxRepository(session, user_id).of_exercise(exercise_id)


async def set_training_max(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    exercise_id: UUID,
    effective_from: date,
    load_kg: Decimal,
) -> TrainingMax:
    """Set the exercise's training max from a date, in kg; again sets the same."""
    if not load_kg > 0:
        raise InvalidFieldError("load", "a training max is more than 0")
    async with unit_of_work(actor, sessions) as session:
        await _reps_exercise(session, actor.user_id, exercise_id)
        return await TrainingMaxRepository(session, actor.user_id).set(
            _row_id(exercise_id, effective_from),
            exercise_id=exercise_id,
            effective_from=effective_from,
            load_kg=load_kg,
        )


async def clear_training_max(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    exercise_id: UUID,
    effective_from: date,
) -> None:
    """Remove the date's training max; earlier ones apply again. Repeat-safe."""
    async with unit_of_work(actor, sessions) as session:
        if await ExerciseRepository(session, actor.user_id).get(exercise_id) is None:
            raise NotFoundError()
        await TrainingMaxRepository(session, actor.user_id).clear(
            exercise_id, effective_from
        )


async def resolve_loads(
    session: AsyncSession, user_id: UUID, targets: Iterable[DatedTarget]
) -> Mapping[UUID, PercentLoad]:
    """Each percentage target's resolved load, by set target ID (TRN-7).

    No percentage targets, no queries; otherwise three, however many.
    """
    wanted = [t for t in targets if t.target.load_percent is not None]
    if not wanted:
        return {}
    profile = await ProfileRepository(session, user_id).current()
    if profile is None:
        raise NotFoundError("This account has no profile yet. Sign in again.")
    today = local_date(seasons.now(), profile.time_zone)
    exercise_ids = sorted({t.exercise_id for t in wanted})
    windows = [window(t.on or today, today) for t in wanted]
    maxes = await TrainingMaxRepository(session, user_id).for_exercises(exercise_ids)
    rows = await RecordedSetRepository(session, user_id).of_exercises_between(
        exercise_ids, min(w[0] for w in windows), max(w[1] for w in windows)
    )
    sets: dict[UUID, list[DatedSet]] = {i: [] for i in exercise_ids}
    for row, entry in rows:
        sets[row.exercise_id].append(
            DatedSet(
                row.session_id,
                entry.local_date,
                SetValues(set_type=row.set_type, reps=row.reps, load_kg=row.load_kg),
            )
        )
    return {
        t.target.id: resolve(
            t.target.load_percent,  # ty: ignore[invalid-argument-type]
            t.on or today,
            today,
            maxes[t.exercise_id],
            sets[t.exercise_id],
        )
        for t in wanted
    }
