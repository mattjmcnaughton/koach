"""Meals, portions, drinks and usual meals, one User's, without deleted ones."""

from collections.abc import Sequence
from datetime import date, time
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from koach.models.entries import Entry
from koach.models.food import Drink, Meal, Portion, UsualMeal, UsualMealPortion
from koach.repositories.base import UserRepository, contains


class MealRepository(UserRepository[Meal]):
    model = Meal

    async def for_entries(self, ids: Sequence[UUID]) -> dict[UUID, Meal]:
        if not ids:
            return {}
        rows = await self.session.scalars(self.select().where(Meal.id.in_(ids)))
        return {row.id: row for row in rows}

    async def newest(
        self, *, q: str | None, before: date | None, limit: int
    ) -> Sequence[Entry]:
        """The entries of the newest `limit` live meals dated before `before`
        whose description or a live portion's food contains `q`, ignoring
        case (T82)."""
        statement = (
            select(Entry)
            .join(Meal, (Meal.id == Entry.id) & (Meal.user_id == Entry.user_id))
            .where(
                Entry.user_id == self.user_id,
                Entry.deleted_at.is_(None),
                Meal.deleted_at.is_(None),
            )
        )
        if before is not None:
            statement = statement.where(Entry.local_date < before)
        if q is not None:
            foods = select(Portion.id).where(
                Portion.user_id == self.user_id,
                Portion.meal_id == Meal.id,
                Portion.deleted_at.is_(None),
                contains(Portion.food, q),
            )
            statement = statement.where(contains(Meal.description, q) | foods.exists())
        return (
            await self.session.scalars(
                statement.order_by(
                    Entry.local_date.desc(),
                    Entry.local_time.desc().nulls_last(),
                    Entry.created_at.desc(),
                    Entry.id.desc(),
                ).limit(limit)
            )
        ).all()


class PortionRepository(UserRepository[Portion]):
    model = Portion

    async def for_meals(self, ids: Sequence[UUID]) -> dict[UUID, list[Portion]]:
        """Each meal's live portions, in order."""
        found: dict[UUID, list[Portion]] = {meal_id: [] for meal_id in ids}
        if ids:
            rows = await self.session.scalars(
                self.select()
                .where(Portion.meal_id.in_(ids))
                .order_by(Portion.position, Portion.id)
            )
            for row in rows:
                found[row.meal_id].append(row)
        return found

    async def soft_delete_of(self, meal_id: UUID) -> None:
        await _soft_delete_where(self, Portion.meal_id == meal_id)


class DrinkRepository(UserRepository[Drink]):
    model = Drink

    async def for_entries(self, ids: Sequence[UUID]) -> dict[UUID, Drink]:
        if not ids:
            return {}
        rows = await self.session.scalars(self.select().where(Drink.id.in_(ids)))
        return {row.id: row for row in rows}


class UsualMealRepository(UserRepository[UsualMeal]):
    model = UsualMeal

    async def recorded(self, usual_meal_id: UUID) -> bool:
        """Whether this User ever saved this ID, deleted or not."""
        found = await self.session.scalar(
            select(UsualMeal.id).where(
                UsualMeal.id == usual_meal_id, UsualMeal.user_id == self.user_id
            )
        )
        return found is not None

    async def all(self) -> Sequence[UsualMeal]:
        return (
            await self.session.scalars(
                self.select().order_by(func.lower(UsualMeal.name), UsualMeal.id)
            )
        ).all()

    async def most_recorded_before(self, before: time) -> UUID | None:
        """The live usual meal recorded most often in meals timed before
        `before`; on a tie, the one whose latest such meal is latest by date
        and time. None when there is none.

        One grouped query, however long the log (UI-10).
        """
        return await self.session.scalar(
            select(Meal.usual_meal_id)
            .join(Entry, Entry.id == Meal.id)
            .join(UsualMeal, UsualMeal.id == Meal.usual_meal_id)
            .where(
                Meal.user_id == self.user_id,
                Meal.deleted_at.is_(None),
                Entry.user_id == self.user_id,
                Entry.deleted_at.is_(None),
                Entry.local_time < before,
                UsualMeal.user_id == self.user_id,
                UsualMeal.deleted_at.is_(None),
            )
            .group_by(Meal.usual_meal_id)
            .order_by(
                func.count().desc(),
                # A date plus a time is a timestamp in Postgres.
                func.max(Entry.local_date + Entry.local_time).desc(),
                Meal.usual_meal_id,
            )
            .limit(1)
        )


class UsualMealPortionRepository(UserRepository[UsualMealPortion]):
    model = UsualMealPortion

    async def for_usual_meals(
        self, ids: Sequence[UUID]
    ) -> dict[UUID, list[UsualMealPortion]]:
        found: dict[UUID, list[UsualMealPortion]] = {meal_id: [] for meal_id in ids}
        if ids:
            rows = await self.session.scalars(
                self.select()
                .where(UsualMealPortion.usual_meal_id.in_(ids))
                .order_by(UsualMealPortion.position, UsualMealPortion.id)
            )
            for row in rows:
                found[row.usual_meal_id].append(row)
        return found

    async def soft_delete_of(self, usual_meal_id: UUID) -> None:
        await _soft_delete_where(self, UsualMealPortion.usual_meal_id == usual_meal_id)


async def _soft_delete_where(repository: UserRepository, condition) -> None:
    model = repository.model
    await repository.session.execute(
        update(model)
        .where(
            condition,
            model.user_id == repository.user_id,
            model.deleted_at.is_(None),
        )
        .values(deleted_at=func.now())
    )


async def soft_delete_food(
    session: AsyncSession, user_id: UUID, entry_id: UUID
) -> None:
    """Soft-delete a meal's or drink's values with its entry; others have none."""
    await PortionRepository(session, user_id).soft_delete_of(entry_id)
    await MealRepository(session, user_id).soft_delete(entry_id)
    await DrinkRepository(session, user_id).soft_delete(entry_id)
