"""Exercises, training sessions and recorded sets, one User's (TDD 5.6)."""

from collections.abc import Sequence
from uuid import UUID, uuid4

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert

from koach.domain.training import LoadUnit
from koach.models.entries import Entry
from koach.models.training import Exercise, RecordedSet, TrainingSession
from koach.repositories.base import UserRepository
from koach.seeds.exercises import SEED_EXERCISES


class ExerciseRepository(UserRepository[Exercise]):
    model = Exercise

    async def library(self) -> Sequence[Exercise]:
        """The User's live exercises, by name."""
        return (
            await self.session.scalars(
                self.select().order_by(func.lower(Exercise.name), Exercise.id)
            )
        ).all()

    async def named(self, name: str) -> Exercise | None:
        """The live exercise with this name, ignoring case."""
        return await self.session.scalar(
            self.select().where(func.lower(Exercise.name) == name.lower())
        )

    async def seed(self, unit: LoadUnit) -> None:
        """Add each seed exercise the User lacks; adds none twice (D4)."""
        await self.session.execute(
            insert(Exercise)
            .values(
                [
                    {
                        "id": uuid4(),
                        "user_id": self.user_id,
                        "name": seed.name,
                        "load_convention": seed.load_convention,
                        "unit": unit,
                        "measured_by": seed.measured_by,
                        "seed_key": seed.seed_key,
                    }
                    for seed in SEED_EXERCISES
                ]
            )
            .on_conflict_do_nothing()
        )

    async def has_recorded_sets(self, exercise_id: UUID) -> bool:
        found = await self.session.scalar(
            select(RecordedSet.id)
            .where(
                RecordedSet.user_id == self.user_id,
                RecordedSet.exercise_id == exercise_id,
                RecordedSet.deleted_at.is_(None),
            )
            .limit(1)
        )
        return found is not None


class TrainingSessionRepository(UserRepository[TrainingSession]):
    model = TrainingSession

    async def for_entries(self, ids: Sequence[UUID]) -> dict[UUID, TrainingSession]:
        if not ids:
            return {}
        rows = await self.session.scalars(
            self.select().where(TrainingSession.id.in_(ids))
        )
        return {row.id: row for row in rows}


class RecordedSetRepository(UserRepository[RecordedSet]):
    model = RecordedSet

    async def for_sessions(self, ids: Sequence[UUID]) -> dict[UUID, list[RecordedSet]]:
        found: dict[UUID, list[RecordedSet]] = {session: [] for session in ids}
        if not ids:
            return found
        rows = await self.session.scalars(
            self.select()
            .where(RecordedSet.session_id.in_(ids))
            .order_by(RecordedSet.position)
        )
        for row in rows:
            found[row.session_id].append(row)
        return found

    async def soft_delete_for_session(self, session_id: UUID) -> None:
        await self.session.execute(
            update(RecordedSet)
            .where(
                RecordedSet.user_id == self.user_id,
                RecordedSet.session_id == session_id,
                RecordedSet.deleted_at.is_(None),
            )
            .values(deleted_at=func.now())
        )

    async def of_exercise(
        self, exercise_id: UUID
    ) -> Sequence[tuple[RecordedSet, Entry]]:
        """Live sets of an exercise in live sessions, with their entries."""
        rows = await self.session.execute(
            select(RecordedSet, Entry)
            .join(Entry, Entry.id == RecordedSet.session_id)
            .where(
                RecordedSet.user_id == self.user_id,
                RecordedSet.exercise_id == exercise_id,
                RecordedSet.deleted_at.is_(None),
                Entry.deleted_at.is_(None),
            )
            .order_by(Entry.local_date, RecordedSet.position)
        )
        return [(row[0], row[1]) for row in rows.all()]
