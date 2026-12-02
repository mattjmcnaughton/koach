"""Season, goal, system, habit, target and check-in rows of one User (TDD 5.2)."""

from collections.abc import Sequence
from datetime import date
from typing import Any, ClassVar
from uuid import UUID, uuid4

from sqlalchemy import func, select, text, tuple_, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import InstrumentedAttribute

from koach.models.seasons import (
    CheckIn,
    Goal,
    Habit,
    HabitTarget,
    Season,
    System,
    SystemGoal,
)
from koach.repositories.base import UserRepository


class SeasonRepository(UserRepository[Season]):
    model = Season

    async def lock_current(self) -> None:
        """Serialize changes to which season is current, until the transaction ends.

        Two at once then run one after the other, so the later one wins; the
        partial unique index still refuses a second current season (U14).
        """
        await self.session.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
            {"key": f"current_season:{self.user_id}"},
        )

    async def fresh(self, season_id: UUID) -> Season | None:
        """The season as committed now, such as after waiting for the lock."""
        return await self.session.scalar(
            self.select()
            .where(Season.id == season_id)
            .execution_options(populate_existing=True)
        )

    async def current(self) -> Season | None:
        return await self.session.scalar(self.select().where(Season.is_current))

    async def clear_current_except(self, season_id: UUID) -> None:
        await self.session.execute(
            update(Season)
            .where(
                Season.user_id == self.user_id,
                Season.is_current,
                Season.id != season_id,
            )
            .values(is_current=False)
        )

    async def newest_first(self) -> Sequence[Season]:
        return (
            await self.session.scalars(
                self.select().order_by(Season.starts_on.desc(), Season.created_at)
            )
        ).all()


class ChildRepository[M: Goal | System | Habit](UserRepository[M]):
    """Goals, systems and habits: ordered under a parent, ended, never deleted."""

    # The column naming the parent: season_id, or system_id for a habit.
    parent_key: ClassVar[str]

    @property
    def parent(self) -> InstrumentedAttribute[UUID]:
        return getattr(self.model, self.parent_key)

    async def any_with_id(self, row_id: UUID) -> M | None:
        """The User's row with this ID, live or deleted; for repeating a create."""
        return await self.session.scalar(
            select(self.model).where(
                self.model.id == row_id, self.model.user_id == self.user_id
            )
        )

    async def lock(self, row_id: UUID) -> M | None:
        """The row, locked so adding under it and removing it run one at a time."""
        return await self.session.scalar(
            self.select().where(self.model.id == row_id).with_for_update()
        )

    async def under(self, parents: Sequence[UUID]) -> Sequence[M]:
        if not parents:
            return []
        return (
            await self.session.scalars(
                self.select()
                .where(self.parent.in_(parents))
                .order_by(self.model.position, self.model.created_at)
            )
        ).all()

    async def with_ids(self, ids: Sequence[UUID]) -> Sequence[M]:
        if not ids:
            return []
        return (
            await self.session.scalars(self.select().where(self.model.id.in_(ids)))
        ).all()

    async def next_position(self, parent: UUID) -> int:
        rows = await self.under([parent])
        return max((row.position for row in rows), default=-1) + 1

    async def end_live(self, parents: Sequence[UUID], day: date) -> None:
        """End every live row under these parents on `day` (D2)."""
        if parents:
            await self.session.execute(
                update(self.model)
                .where(
                    self.model.user_id == self.user_id,
                    self.parent.in_(parents),
                    self.model.deleted_at.is_(None),
                    self.model.ended_on.is_(None),
                )
                .values(ended_on=day)
            )


class GoalRepository(ChildRepository[Goal]):
    model = Goal
    parent_key = "season_id"


class SystemRepository(ChildRepository[System]):
    """Systems belong to a season, as goals do; links name the goals (T71)."""

    model = System
    parent_key = "season_id"

    async def serving(
        self, goals: Sequence[UUID], *, locked: bool = False
    ) -> Sequence[System]:
        """The live systems linked to any of these goals; `locked` takes their
        row locks, so a later read sees what a concurrent writer committed."""
        if not goals:
            return []
        query = (
            self.select()
            .where(
                System.ended_on.is_(None),
                System.id.in_(
                    select(SystemGoal.system_id).where(
                        SystemGoal.user_id == self.user_id,
                        SystemGoal.deleted_at.is_(None),
                        SystemGoal.goal_id.in_(goals),
                    )
                ),
            )
            .order_by(System.position, System.created_at, System.id)
        )
        if locked:
            query = query.with_for_update()
        return (await self.session.scalars(query)).all()

    async def end(self, systems: Sequence[UUID], day: date) -> None:
        """End these systems on `day` where they are live (D2)."""
        if systems:
            await self.session.execute(
                update(System)
                .where(
                    System.user_id == self.user_id,
                    System.id.in_(systems),
                    System.deleted_at.is_(None),
                    System.ended_on.is_(None),
                )
                .values(ended_on=day)
            )


class SystemGoalRepository(UserRepository[SystemGoal]):
    """Which goals each system serves: live links only, never hard-deleted."""

    model = SystemGoal

    async def of(self, systems: Sequence[UUID]) -> Sequence[SystemGoal]:
        """Live links of these systems, in the order they were linked."""
        if not systems:
            return []
        return (
            await self.session.scalars(
                self.select()
                .where(SystemGoal.system_id.in_(systems))
                .order_by(SystemGoal.created_at, SystemGoal.id)
            )
        ).all()

    async def link(self, system_id: UUID, goal_ids: Sequence[UUID]) -> None:
        """Link the system to each goal; a live link stays as it is."""
        if goal_ids:
            await self.session.execute(
                insert(SystemGoal)
                .values(
                    [
                        {
                            "id": uuid4(),
                            "user_id": self.user_id,
                            "system_id": system_id,
                            "goal_id": goal_id,
                            # Per row, so goals linked together keep their order.
                            "created_at": func.clock_timestamp(),
                        }
                        for goal_id in goal_ids
                    ]
                )
                .on_conflict_do_nothing(
                    index_elements=["system_id", "goal_id"],
                    index_where=SystemGoal.deleted_at.is_(None),
                )
            )

    async def unlink(self, system_id: UUID, goal_ids: Sequence[UUID]) -> None:
        if goal_ids:
            await self.session.execute(
                update(SystemGoal)
                .where(
                    SystemGoal.user_id == self.user_id,
                    SystemGoal.system_id == system_id,
                    SystemGoal.goal_id.in_(goal_ids),
                    SystemGoal.deleted_at.is_(None),
                )
                .values(deleted_at=func.now())
            )


class HabitRepository(ChildRepository[Habit]):
    model = Habit
    parent_key = "system_id"


class HabitTargetRepository(UserRepository[HabitTarget]):
    model = HabitTarget

    async def set(self, row_id: UUID, **values: Any) -> HabitTarget:
        """Write the target for its date, updating the row if it exists (SEA-4).

        Setting the same values again writes nothing, so it adds no audit row.
        """
        statement = insert(HabitTarget).values(
            id=row_id, user_id=self.user_id, **values
        )
        await self.session.execute(
            statement.on_conflict_do_update(
                index_elements=["id"],
                # Only these may change: koach_app can update nothing else.
                set_={
                    "value": statement.excluded.value,
                    "direction": statement.excluded.direction,
                    "tolerance": statement.excluded.tolerance,
                },
                where=(HabitTarget.user_id == self.user_id)
                & (
                    HabitTarget.value.is_distinct_from(statement.excluded.value)
                    | HabitTarget.direction.is_distinct_from(
                        statement.excluded.direction
                    )
                    | HabitTarget.tolerance.is_distinct_from(
                        statement.excluded.tolerance
                    )
                ),
            )
        )
        found = await self.session.scalar(
            self.select()
            .where(HabitTarget.id == row_id)
            .execution_options(populate_existing=True)
        )
        assert found is not None
        return found

    async def for_habits(self, habits: Sequence[UUID]) -> Sequence[HabitTarget]:
        if not habits:
            return []
        return (
            await self.session.scalars(
                self.select()
                .where(HabitTarget.habit_id.in_(habits))
                .order_by(HabitTarget.effective_from)
            )
        ).all()


class CheckInRepository(UserRepository[CheckIn]):
    model = CheckIn

    async def answer(self, row_id: UUID, **values: Any) -> CheckIn:
        """Set the period's one answer (SEA-5, U14); the same answer writes nothing.

        A new answer replaces the period's live one in place, keeping its source:
        changing a row never changes who recorded it (ADR 0008).
        """
        statement = insert(CheckIn).values(id=row_id, user_id=self.user_id, **values)
        await self.session.execute(
            statement.on_conflict_do_update(
                index_elements=["habit_id", "period_start"],
                index_where=CheckIn.deleted_at.is_(None),
                set_={"answer": statement.excluded.answer},
                where=(CheckIn.user_id == self.user_id)
                & CheckIn.answer.is_distinct_from(statement.excluded.answer),
            )
        )
        found = await self.for_period(values["habit_id"], values["period_start"])
        assert found is not None
        return found

    async def for_period(self, habit_id: UUID, period_start: date) -> CheckIn | None:
        return await self.session.scalar(
            self.select()
            .where(CheckIn.habit_id == habit_id, CheckIn.period_start == period_start)
            .execution_options(populate_existing=True)
        )

    async def for_periods(
        self, keys: Sequence[tuple[UUID, date]]
    ) -> dict[tuple[UUID, date], CheckIn]:
        if not keys:
            return {}
        rows = await self.session.scalars(
            self.select().where(
                tuple_(CheckIn.habit_id, CheckIn.period_start).in_(list(keys))
            )
        )
        return {(row.habit_id, row.period_start): row for row in rows}
