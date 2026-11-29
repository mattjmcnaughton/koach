"""Plan items, planned workouts and outcomes, one User's (TDD 5.5)."""

from collections.abc import Sequence
from datetime import date
from uuid import UUID

from sqlalchemy import case, exists, func, select, update

from koach.domain.training import ActivityType
from koach.models.entries import Entry
from koach.models.plans import Outcome, PlanItem, PlannedWorkout
from koach.repositories.base import UserRepository

# By date, rest first, then by time and when made: the preview of an off day
# and its confirm list a date's plan items in this one order.
_ORDER = (
    PlanItem.local_date,
    case((PlanItem.kind == "rest", 0), else_=1),
    PlanItem.local_time.nulls_last(),
    PlanItem.created_at,
    PlanItem.id,
)


class PlanItemRepository(UserRepository[PlanItem]):
    model = PlanItem

    async def ever(self, plan_item_id: UUID) -> PlanItem | None:
        """This User's plan item with this ID, deleted or not."""
        return await self.session.scalar(
            select(PlanItem).where(
                PlanItem.id == plan_item_id, PlanItem.user_id == self.user_id
            )
        )

    async def locked(self, plan_item_id: UUID) -> PlanItem | None:
        """The live plan item, held FOR UPDATE until the transaction ends.

        Every write to a plan item or its outcome takes this lock first, so a
        revision and an outcome, or two outcomes, run one after the other.
        """
        return await self.session.scalar(
            self.select()
            .where(PlanItem.id == plan_item_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )

    async def between(self, start: date, end: date) -> Sequence[PlanItem]:
        """Live plan items dated `start` to `end`: by date, rest first, then made."""
        return (
            await self.session.scalars(
                self.select()
                .where(PlanItem.local_date.between(start, end))
                .order_by(*_ORDER)
            )
        ).all()

    async def on_locked(self, day: date) -> Sequence[PlanItem]:
        """Live plan items dated `day`, each held FOR UPDATE, in the order read.

        Read their outcomes after this returns: an outcome write takes the
        plan item's lock first, so none can change until the transaction ends.
        """
        return (
            await self.session.scalars(
                self.select()
                .where(PlanItem.local_date == day)
                .order_by(*_ORDER)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
        ).all()

    async def unrecorded_workouts(
        self, day: date, activity_type: ActivityType
    ) -> Sequence[UUID]:
        """Live planned workouts of `activity_type` on `day` with no outcome."""
        has_outcome = exists().where(
            Outcome.plan_item_id == PlanItem.id, Outcome.deleted_at.is_(None)
        )
        return (
            await self.session.scalars(
                select(PlanItem.id)
                .join(PlannedWorkout, PlannedWorkout.id == PlanItem.id)
                .where(
                    PlanItem.user_id == self.user_id,
                    PlanItem.deleted_at.is_(None),
                    PlanItem.local_date == day,
                    PlannedWorkout.activity_type == activity_type,
                    ~has_outcome,
                )
                .order_by(
                    PlanItem.local_time.nulls_last(), PlanItem.created_at, PlanItem.id
                )
            )
        ).all()

    async def listed(self, ids: Sequence[UUID]) -> list[PlanItem]:
        """These live plan items, in the order given; no lock."""
        if not ids:
            return []
        rows = await self.session.scalars(self.select().where(PlanItem.id.in_(ids)))
        found = {row.id: row for row in rows}
        return [found[i] for i in ids if i in found]

    async def locked_many(self, ids: Sequence[UUID]) -> Sequence[PlanItem]:
        """Live plan items, each held FOR UPDATE, locked in `_ORDER`.

        The order `on_locked` locks a date's items in, so two writes over
        overlapping items wait for each other instead of deadlocking.
        """
        if not ids:
            return []
        return (
            await self.session.scalars(
                self.select()
                .where(PlanItem.id.in_(ids))
                .order_by(*_ORDER)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
        ).all()

    async def rest_on(self, day: date) -> PlanItem | None:
        return await self.session.scalar(
            self.select().where(PlanItem.kind == "rest", PlanItem.local_date == day)
        )


class PlannedWorkoutRepository(UserRepository[PlannedWorkout]):
    model = PlannedWorkout

    async def for_items(self, ids: Sequence[UUID]) -> dict[UUID, PlannedWorkout]:
        if not ids:
            return {}
        rows = await self.session.scalars(
            self.select().where(PlannedWorkout.id.in_(ids))
        )
        return {row.id: row for row in rows}

    async def of_run(self, run_id: UUID) -> Sequence[UUID]:
        """The live planned workouts a program run made, by date (T48)."""
        return (
            await self.session.scalars(
                select(PlannedWorkout.id)
                .join(PlanItem, PlanItem.id == PlannedWorkout.id)
                .where(
                    PlannedWorkout.user_id == self.user_id,
                    PlannedWorkout.program_run_id == run_id,
                    PlanItem.deleted_at.is_(None),
                )
                .order_by(*_ORDER)
            )
        ).all()

    async def later_weeks(
        self, run_id: UUID, template_id: UUID, week: int
    ) -> Sequence[tuple[PlanItem, PlannedWorkout]]:
        """A run's live workouts of one template from `week` on, by week and date."""
        rows = await self.session.execute(
            select(PlanItem, PlannedWorkout)
            .join(PlannedWorkout, PlannedWorkout.id == PlanItem.id)
            .where(
                PlanItem.user_id == self.user_id,
                PlanItem.deleted_at.is_(None),
                PlannedWorkout.program_run_id == run_id,
                PlannedWorkout.template_id == template_id,
                PlannedWorkout.program_week >= week,
            )
            .order_by(PlannedWorkout.program_week, *_ORDER)
        )
        return [(item, workout) for item, workout in rows.tuples()]


class OutcomeRepository(UserRepository[Outcome]):
    model = Outcome

    async def current(self, plan_item_id: UUID) -> Outcome | None:
        return await self.session.scalar(
            self.select().where(Outcome.plan_item_id == plan_item_id)
        )

    async def for_items(
        self, ids: Sequence[UUID]
    ) -> dict[UUID, tuple[Outcome, Entry | None]]:
        """Each plan item's live outcome with its live entry; one query."""
        if not ids:
            return {}
        rows = await self.session.execute(
            select(Outcome, Entry)
            .outerjoin(
                Entry,
                (Entry.id == Outcome.entry_id)
                & (Entry.user_id == Outcome.user_id)
                & Entry.deleted_at.is_(None),
            )
            .where(
                Outcome.user_id == self.user_id,
                Outcome.deleted_at.is_(None),
                Outcome.plan_item_id.in_(ids),
            )
        )
        return {outcome.plan_item_id: (outcome, entry) for outcome, entry in rows}

    async def plan_item_of(self, entry_id: UUID) -> UUID | None:
        """The plan item whose live outcome this entry made, if any."""
        return await self.session.scalar(
            select(Outcome.plan_item_id).where(
                Outcome.user_id == self.user_id,
                Outcome.entry_id == entry_id,
                Outcome.deleted_at.is_(None),
            )
        )

    async def clear(self, plan_item_id: UUID) -> None:
        await self.session.execute(
            update(Outcome)
            .where(
                Outcome.user_id == self.user_id,
                Outcome.plan_item_id == plan_item_id,
                Outcome.deleted_at.is_(None),
            )
            .values(deleted_at=func.now())
        )

    async def clear_for_entry(self, entry_id: UUID) -> None:
        """The outcomes an entry made go with it (PLAN-5)."""
        await self.session.execute(
            update(Outcome)
            .where(
                Outcome.user_id == self.user_id,
                Outcome.entry_id == entry_id,
                Outcome.deleted_at.is_(None),
            )
            .values(deleted_at=func.now())
        )
