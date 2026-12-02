"""Workout templates, workout exercises and set targets, one User's (TDD 5.6)."""

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.orm import InstrumentedAttribute

from koach.models.templates import SetTargetRow, WorkoutExercise, WorkoutTemplate
from koach.repositories.base import UserRepository


class TemplateRepository(UserRepository[WorkoutTemplate]):
    model = WorkoutTemplate

    async def all(self) -> Sequence[WorkoutTemplate]:
        """The User's live templates, by name."""
        return (
            await self.session.scalars(
                self.select().order_by(
                    func.lower(WorkoutTemplate.name), WorkoutTemplate.id
                )
            )
        ).all()

    async def locked(self, template_id: UUID) -> WorkoutTemplate | None:
        """The live template, locked FOR UPDATE, so its goals change one
        edit at a time and planning from it waits (T72)."""
        return await self.session.scalar(
            self.select()
            .where(WorkoutTemplate.id == template_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )

    async def live_locked(self, ids: Sequence[UUID]) -> dict[UUID, WorkoutTemplate]:
        """These live templates, share-locked so none is removed meanwhile."""
        if not ids:
            return {}
        rows = await self.session.scalars(
            self.select()
            .where(WorkoutTemplate.id.in_(ids))
            .order_by(WorkoutTemplate.id)
            .with_for_update(read=True)
        )
        return {t.id: t for t in rows}

    async def names(self, ids: Sequence[UUID]) -> dict[UUID, tuple[str, bool]]:
        """Each template's name, removed ones too, and whether it is still live."""
        if not ids:
            return {}
        rows = await self.session.execute(
            select(
                WorkoutTemplate.id,
                WorkoutTemplate.name,
                WorkoutTemplate.deleted_at.is_(None),
            ).where(
                WorkoutTemplate.user_id == self.user_id, WorkoutTemplate.id.in_(ids)
            )
        )
        return {i: (name, live) for i, name, live in rows.tuples()}


class WorkoutExerciseRepository(UserRepository[WorkoutExercise]):
    model = WorkoutExercise

    async def live_shared(self, workout_exercise_id: UUID) -> WorkoutExercise | None:
        """A live workout exercise, share-locked so no save replaces it meanwhile.

        A save that came first has removed it, so it reads as not found (T50).
        """
        return await self.session.scalar(
            self.select()
            .where(WorkoutExercise.id == workout_exercise_id)
            .with_for_update(read=True)
        )

    async def for_templates(
        self, ids: Sequence[UUID]
    ) -> dict[UUID, list[WorkoutExercise]]:
        """Each template's live exercises, in order; one query for any number."""
        return await self._for(WorkoutExercise.template_id, ids)

    async def for_planned_workouts(
        self, ids: Sequence[UUID]
    ) -> dict[UUID, list[WorkoutExercise]]:
        """Each planned workout's live exercises, in order; one query (T15)."""
        return await self._for(WorkoutExercise.planned_workout_id, ids)

    async def _for(
        self, owner: InstrumentedAttribute[UUID | None], ids: Sequence[UUID]
    ) -> dict[UUID, list[WorkoutExercise]]:
        found: dict[UUID, list[WorkoutExercise]] = {i: [] for i in ids}
        if not ids:
            return found
        rows = await self.session.scalars(
            self.select().where(owner.in_(ids)).order_by(WorkoutExercise.position)
        )
        for row in rows:
            key = getattr(row, owner.key)
            assert key is not None
            found[key].append(row)
        return found

    async def soft_delete_for_template(self, template_id: UUID) -> list[UUID]:
        """Mark a template's live exercises deleted; returns their IDs."""
        return await self._soft_delete_for(WorkoutExercise.template_id, template_id)

    async def soft_delete_for_planned_workout(self, workout_id: UUID) -> list[UUID]:
        """Mark a planned workout's live exercises deleted; returns their IDs."""
        return await self._soft_delete_for(
            WorkoutExercise.planned_workout_id, workout_id
        )

    async def _soft_delete_for(
        self, owner: InstrumentedAttribute[UUID | None], owner_id: UUID
    ) -> list[UUID]:
        deleted = await self.session.scalars(
            update(WorkoutExercise)
            .where(
                WorkoutExercise.user_id == self.user_id,
                owner == owner_id,
                WorkoutExercise.deleted_at.is_(None),
            )
            .values(deleted_at=func.now())
            .returning(WorkoutExercise.id)
        )
        return list(deleted)

    async def names_exercise(self, exercise_id: UUID, *, percent: bool = False) -> bool:
        """Whether a live workout exercise with set targets names this exercise.

        With `percent`, only set targets whose load is a percentage count (T47).
        """
        statement = (
            select(SetTargetRow.id)
            .join(
                WorkoutExercise,
                WorkoutExercise.id == SetTargetRow.workout_exercise_id,
            )
            .where(
                WorkoutExercise.user_id == self.user_id,
                WorkoutExercise.exercise_id == exercise_id,
                WorkoutExercise.deleted_at.is_(None),
                SetTargetRow.deleted_at.is_(None),
            )
            .limit(1)
        )
        if percent:
            statement = statement.where(SetTargetRow.load_kind == "percent")
        return await self.session.scalar(statement) is not None


class SetTargetRepository(UserRepository[SetTargetRow]):
    model = SetTargetRow

    async def for_workout_exercises(
        self, ids: Sequence[UUID]
    ) -> dict[UUID, list[SetTargetRow]]:
        """Each workout exercise's live set targets, in order; one query."""
        found: dict[UUID, list[SetTargetRow]] = {i: [] for i in ids}
        if not ids:
            return found
        rows = await self.session.scalars(
            self.select()
            .where(SetTargetRow.workout_exercise_id.in_(ids))
            .order_by(SetTargetRow.position)
        )
        for row in rows:
            found[row.workout_exercise_id].append(row)
        return found

    async def exercises_of(self, ids: Sequence[UUID]) -> dict[UUID, UUID]:
        """Each of the User's set targets' exercise, by target ID; one query.

        Removed targets too: a recorded set keeps naming the planned set it
        answered after the plan is revised, so an edit can send it back (T73).
        """
        if not ids:
            return {}
        rows = await self.session.execute(
            select(SetTargetRow.id, WorkoutExercise.exercise_id)
            .join(
                WorkoutExercise,
                (WorkoutExercise.id == SetTargetRow.workout_exercise_id)
                & (WorkoutExercise.user_id == SetTargetRow.user_id),
            )
            .where(SetTargetRow.user_id == self.user_id, SetTargetRow.id.in_(ids))
        )
        return dict(rows.tuples().all())

    async def soft_delete_for(self, workout_exercise_ids: Sequence[UUID]) -> None:
        if not workout_exercise_ids:
            return
        await self.session.execute(
            update(SetTargetRow)
            .where(
                SetTargetRow.user_id == self.user_id,
                SetTargetRow.workout_exercise_id.in_(workout_exercise_ids),
                SetTargetRow.deleted_at.is_(None),
            )
            .values(deleted_at=func.now())
        )
