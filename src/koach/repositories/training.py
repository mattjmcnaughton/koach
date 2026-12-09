"""Exercises, training sessions and recorded sets, one User's (TDD 5.6)."""

from collections.abc import Sequence
from datetime import date
from uuid import UUID, uuid4

from sqlalchemy import Select, func, select, update
from sqlalchemy.dialects.postgresql import insert

from koach.domain.training import ActivityType, LoadUnit
from koach.models.entries import Entry
from koach.models.seasons import Goal
from koach.models.training import (
    Exercise,
    ExerciseNote,
    RecordedSet,
    RunSplit,
    TrainingSession,
)
from koach.repositories.base import UserRepository, contains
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

    async def locked(
        self, exercise_id: UUID, *, update: bool = False
    ) -> Exercise | None:
        """The live exercise, locked until the transaction ends.

        A share lock for a write that relies on how it is measured (a recorded
        set, a goal); an update lock for a change to it, so the two serialize.
        """
        statement = self.select().where(Exercise.id == exercise_id)
        locked = (
            statement.with_for_update()
            if update
            else statement.with_for_update(read=True)
        )
        return await self.session.scalar(locked)

    async def lock_shared(self, ids: Sequence[UUID]) -> None:
        """Share-lock these exercises, so how they are measured can't change."""
        if ids:
            await self.session.execute(
                self.select().where(Exercise.id.in_(ids)).with_for_update(read=True)
            )

    async def has_goals(self, exercise_id: UUID) -> bool:
        """Whether a goal, live or ended, reads this exercise's personal records."""
        found = await self.session.scalar(
            select(Goal.id)
            .where(
                Goal.user_id == self.user_id,
                Goal.exercise_id == exercise_id,
                Goal.deleted_at.is_(None),
            )
            .limit(1)
        )
        return found is not None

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

    def _finished(
        self,
        activity_type: ActivityType | None,
        exercise_id: UUID | None,
        exercise: str | None,
    ) -> Select[tuple[Entry, TrainingSession]]:
        """Live, finished sessions with their entries, matching every filter
        given; `exercise` matches the name of an exercise with a live set."""
        statement = (
            select(Entry, TrainingSession)
            .join(
                TrainingSession,
                (TrainingSession.id == Entry.id)
                & (TrainingSession.user_id == Entry.user_id),
            )
            .where(
                Entry.user_id == self.user_id,
                Entry.deleted_at.is_(None),
                TrainingSession.deleted_at.is_(None),
                TrainingSession.finished_at.is_not(None),
            )
        )
        if activity_type is not None:
            statement = statement.where(TrainingSession.activity_type == activity_type)
        if exercise_id is None and exercise is None:
            return statement
        sets = select(RecordedSet.id).where(
            RecordedSet.user_id == self.user_id,
            RecordedSet.session_id == TrainingSession.id,
            RecordedSet.deleted_at.is_(None),
        )
        if exercise_id is not None:
            sets = sets.where(RecordedSet.exercise_id == exercise_id)
        if exercise is not None:
            sets = sets.join(
                Exercise,
                (Exercise.id == RecordedSet.exercise_id)
                & (Exercise.user_id == RecordedSet.user_id),
            ).where(contains(Exercise.name, exercise))
        return statement.where(sets.exists())

    async def between(
        self,
        start: date,
        end: date,
        *,
        activity_type: ActivityType | None = None,
        exercise_id: UUID | None = None,
        exercise: str | None = None,
    ) -> Sequence[tuple[Entry, TrainingSession]]:
        """Finished sessions dated `start` to `end`, oldest first."""
        rows = await self.session.execute(
            self._finished(activity_type, exercise_id, exercise)
            .where(Entry.local_date.between(start, end))
            .order_by(
                Entry.local_date,
                Entry.local_time.nulls_last(),
                Entry.created_at,
                Entry.id,
            )
        )
        return rows.tuples().all()

    async def newest(
        self,
        before: date | None,
        limit: int,
        *,
        activity_type: ActivityType | None = None,
        exercise_id: UUID | None = None,
        exercise: str | None = None,
    ) -> Sequence[tuple[Entry, TrainingSession]]:
        """The newest `limit` finished sessions dated before `before` (T82)."""
        statement = self._finished(activity_type, exercise_id, exercise)
        if before is not None:
            statement = statement.where(Entry.local_date < before)
        rows = await self.session.execute(
            statement.order_by(
                Entry.local_date.desc(),
                Entry.local_time.desc().nulls_last(),
                Entry.created_at.desc(),
                Entry.id.desc(),
            ).limit(limit)
        )
        return rows.tuples().all()

    async def in_progress(self) -> TrainingSession | None:
        """The User's one live workout still in progress, if any (T74)."""
        return await self.session.scalar(
            self.select().where(TrainingSession.finished_at.is_(None))
        )

    async def locked(self, entry_id: UUID) -> TrainingSession | None:
        """The live session, locked until the transaction ends, so a live
        workout's ticks and its Finish run one after the other (T74)."""
        return await self.session.scalar(
            self.select().where(TrainingSession.id == entry_id).with_for_update()
        )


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
        """Live sets of an exercise in live, finished sessions, with their entries."""
        rows = await self.session.execute(
            self._finished()
            .where(
                RecordedSet.exercise_id == exercise_id,
            )
            .order_by(Entry.local_date, RecordedSet.position)
        )
        return [(row[0], row[1]) for row in rows.all()]

    async def of_exercises_between(
        self, exercise_ids: Sequence[UUID], first: date, last: date
    ) -> Sequence[tuple[RecordedSet, Entry]]:
        """Live sets of these exercises in live, finished sessions dated `first`
        to `last`."""
        rows = await self.session.execute(
            self._finished().where(
                RecordedSet.exercise_id.in_(exercise_ids),
                Entry.local_date.between(first, last),
            )
        )
        return [(row[0], row[1]) for row in rows.all()]

    async def last_time(
        self, exercise_ids: Sequence[UUID], before: UUID
    ) -> dict[UUID, tuple[date, list[RecordedSet]]]:
        """Each exercise's sets in the newest finished session that has it,
        other than `before`, with that session's date: "last time" (T74)."""
        found: dict[UUID, tuple[date, list[RecordedSet]]] = {}
        if not exercise_ids:
            return found
        newest = (
            select(RecordedSet.exercise_id, RecordedSet.session_id)
            .join(
                TrainingSession,
                (TrainingSession.id == RecordedSet.session_id)
                & (TrainingSession.user_id == RecordedSet.user_id),
            )
            .join(Entry, Entry.id == RecordedSet.session_id)
            .where(
                *self._live(),
                RecordedSet.exercise_id.in_(exercise_ids),
                RecordedSet.session_id != before,
            )
            .distinct(RecordedSet.exercise_id)
            .order_by(
                RecordedSet.exercise_id,
                Entry.local_date.desc(),
                Entry.created_at.desc(),
            )
            .subquery()
        )
        rows = await self.session.execute(
            self._finished()
            .join(
                newest,
                (newest.c.exercise_id == RecordedSet.exercise_id)
                & (newest.c.session_id == RecordedSet.session_id),
            )
            .order_by(RecordedSet.position)
        )
        for row, entry in rows.tuples():
            found.setdefault(row.exercise_id, (entry.local_date, []))[1].append(row)
        return found

    def _live(self):
        return (
            RecordedSet.user_id == self.user_id,
            RecordedSet.deleted_at.is_(None),
            TrainingSession.deleted_at.is_(None),
            TrainingSession.finished_at.is_not(None),
            Entry.deleted_at.is_(None),
        )

    def _finished(self):
        """Live sets with their entries, from live sessions finished (T74): a
        session in progress changes no record until it is finished."""
        return (
            select(RecordedSet, Entry)
            .join(
                TrainingSession,
                (TrainingSession.id == RecordedSet.session_id)
                & (TrainingSession.user_id == RecordedSet.user_id),
            )
            .join(Entry, Entry.id == RecordedSet.session_id)
            .where(*self._live())
        )


class RunSplitRepository(UserRepository[RunSplit]):
    model = RunSplit

    async def for_sessions(self, ids: Sequence[UUID]) -> dict[UUID, list[RunSplit]]:
        found: dict[UUID, list[RunSplit]] = {session: [] for session in ids}
        if not ids:
            return found
        rows = await self.session.scalars(
            self.select()
            .where(RunSplit.session_id.in_(ids))
            .order_by(RunSplit.position)
        )
        for row in rows:
            found[row.session_id].append(row)
        return found

    async def soft_delete_for_session(self, session_id: UUID) -> None:
        await self.session.execute(
            update(RunSplit)
            .where(
                RunSplit.user_id == self.user_id,
                RunSplit.session_id == session_id,
                RunSplit.deleted_at.is_(None),
            )
            .values(deleted_at=func.now())
        )


class ExerciseNoteRepository(UserRepository[ExerciseNote]):
    model = ExerciseNote

    async def for_sessions(self, ids: Sequence[UUID]) -> dict[UUID, dict[UUID, str]]:
        """Each session's notes by exercise."""
        found: dict[UUID, dict[UUID, str]] = {session: {} for session in ids}
        if not ids:
            return found
        rows = await self.session.scalars(
            self.select().where(ExerciseNote.session_id.in_(ids))
        )
        for row in rows:
            found[row.session_id][row.exercise_id] = row.note
        return found

    async def of(self, session_id: UUID, exercise_id: UUID) -> ExerciseNote | None:
        return await self.session.scalar(
            self.select().where(
                ExerciseNote.session_id == session_id,
                ExerciseNote.exercise_id == exercise_id,
            )
        )
