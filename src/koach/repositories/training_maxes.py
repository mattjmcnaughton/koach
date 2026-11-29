"""Training maxes, one User's (T47, TDD R2 5.4)."""

from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, update
from sqlalchemy.dialects.postgresql import insert

from koach.models.training_maxes import TrainingMax
from koach.repositories.base import UserRepository


class TrainingMaxRepository(UserRepository[TrainingMax]):
    model = TrainingMax

    async def set(
        self, row_id: UUID, *, exercise_id: UUID, effective_from: date, load_kg: Decimal
    ) -> TrainingMax:
        """Write the date's training max; the same value again writes nothing.

        The ID derives from the exercise and date, so a date cleared and set
        again brings its row back with the new value.
        """
        statement = insert(TrainingMax).values(
            id=row_id,
            user_id=self.user_id,
            exercise_id=exercise_id,
            effective_from=effective_from,
            load_kg=load_kg,
        )
        await self.session.execute(
            statement.on_conflict_do_update(
                index_elements=["id"],
                # Only these may change: koach_app can update nothing else.
                set_={"load_kg": statement.excluded.load_kg, "deleted_at": None},
                where=(TrainingMax.user_id == self.user_id)
                & (
                    TrainingMax.load_kg.is_distinct_from(statement.excluded.load_kg)
                    | TrainingMax.deleted_at.is_not(None)
                ),
            )
        )
        found = await self.session.scalar(
            self.select()
            .where(TrainingMax.id == row_id)
            .execution_options(populate_existing=True)
        )
        assert found is not None
        return found

    async def of_exercise(self, exercise_id: UUID) -> Sequence[TrainingMax]:
        """An exercise's live training maxes, by date."""
        return (
            await self.session.scalars(
                self.select()
                .where(TrainingMax.exercise_id == exercise_id)
                .order_by(TrainingMax.effective_from)
            )
        ).all()

    async def for_exercises(
        self, ids: Sequence[UUID]
    ) -> dict[UUID, list[tuple[date, Decimal]]]:
        """Each exercise's live `(effective_from, load_kg)`, in one query."""
        found: dict[UUID, list[tuple[date, Decimal]]] = {i: [] for i in ids}
        rows = await self.session.scalars(
            self.select().where(TrainingMax.exercise_id.in_(ids))
        )
        for row in rows:
            found[row.exercise_id].append((row.effective_from, row.load_kg))
        return found

    async def clear(self, exercise_id: UUID, effective_from: date) -> None:
        """Soft-delete the date's live training max; again changes nothing."""
        await self.session.execute(
            update(TrainingMax)
            .where(
                TrainingMax.user_id == self.user_id,
                TrainingMax.exercise_id == exercise_id,
                TrainingMax.effective_from == effective_from,
                TrainingMax.deleted_at.is_(None),
            )
            .values(deleted_at=func.now())
        )
