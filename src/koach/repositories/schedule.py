"""Owner-scoped schedule persistence without transaction ownership."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from sqlalchemy import select

from koach.models import (
    Account,
    HealthSeason,
    PlannedRestDay,
    PlannedWorkout,
    TrainingSession,
    WorkoutTemplate,
)

if TYPE_CHECKING:
    import uuid
    from datetime import date

    from sqlalchemy.ext.asyncio import AsyncSession

    from koach.models.training import WorkoutOutcome


class ScheduleRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def lock_account(self, account_id: uuid.UUID) -> Account:
        account = await self.session.scalar(
            select(Account).where(Account.id == account_id).with_for_update()
        )
        if account is None:
            raise LookupError("account not found")
        return account

    async def lock_account_for_read(self, account_id: uuid.UUID) -> None:
        found = await self.session.scalar(
            select(Account.id)
            .where(Account.id == account_id)
            .with_for_update(read=True)
        )
        if found is None:
            raise LookupError("account not found")

    async def get_season(
        self, account_id: uuid.UUID, season_id: uuid.UUID
    ) -> HealthSeason | None:
        return await self.session.scalar(
            select(HealthSeason).where(
                HealthSeason.account_id == account_id,
                HealthSeason.id == season_id,
            )
        )

    async def get_active_template(
        self, account_id: uuid.UUID, template_id: uuid.UUID
    ) -> WorkoutTemplate | None:
        return await self.session.scalar(
            select(WorkoutTemplate).where(
                WorkoutTemplate.account_id == account_id,
                WorkoutTemplate.id == template_id,
                WorkoutTemplate.archived_at.is_(None),
            )
        )

    async def get_rest_on(
        self, account_id: uuid.UUID, planned_on: date
    ) -> PlannedRestDay | None:
        return await self.session.scalar(
            select(PlannedRestDay).where(
                PlannedRestDay.account_id == account_id,
                PlannedRestDay.planned_on == planned_on,
            )
        )

    async def has_workout_on(self, account_id: uuid.UUID, planned_on: date) -> bool:
        return (
            await self.session.scalar(
                select(PlannedWorkout.id)
                .where(
                    PlannedWorkout.account_id == account_id,
                    PlannedWorkout.planned_on == planned_on,
                )
                .limit(1)
            )
            is not None
        )

    async def create_workout(
        self,
        account_id: uuid.UUID,
        *,
        season_id: uuid.UUID,
        planned_on: date,
        template_id: uuid.UUID | None,
        name: str,
        activity_type: str,
        prescription: dict[str, Any],
    ) -> PlannedWorkout:
        plan = PlannedWorkout(
            account_id=account_id,
            season_id=season_id,
            planned_on=planned_on,
            template_id=template_id,
            name=name,
            activity_type=activity_type,
            prescription=prescription,
        )
        self.session.add(plan)
        await self.session.flush()
        return plan

    async def create_rest(
        self, account_id: uuid.UUID, season_id: uuid.UUID, planned_on: date
    ) -> PlannedRestDay:
        rest = PlannedRestDay(
            account_id=account_id, season_id=season_id, planned_on=planned_on
        )
        self.session.add(rest)
        await self.session.flush()
        return rest

    async def get_workout_for_update(
        self, account_id: uuid.UUID, plan_id: uuid.UUID
    ) -> PlannedWorkout | None:
        return await self.session.scalar(
            select(PlannedWorkout)
            .where(
                PlannedWorkout.account_id == account_id,
                PlannedWorkout.id == plan_id,
            )
            .with_for_update()
        )

    async def get_rest_for_update(
        self, account_id: uuid.UUID, rest_id: uuid.UUID
    ) -> PlannedRestDay | None:
        return await self.session.scalar(
            select(PlannedRestDay)
            .where(
                PlannedRestDay.account_id == account_id,
                PlannedRestDay.id == rest_id,
            )
            .with_for_update()
        )

    async def has_session(self, plan_id: uuid.UUID) -> bool:
        return (
            await self.session.scalar(
                select(TrainingSession.id)
                .where(TrainingSession.planned_workout_id == plan_id)
                .limit(1)
            )
            is not None
        )

    async def get_training_session_for_plan(
        self, account_id: uuid.UUID, plan_id: uuid.UUID
    ) -> TrainingSession | None:
        return await self.session.scalar(
            select(TrainingSession).where(
                TrainingSession.account_id == account_id,
                TrainingSession.planned_workout_id == plan_id,
            )
        )

    async def get_training_session_for_plan_for_update(
        self, account_id: uuid.UUID, plan_id: uuid.UUID
    ) -> TrainingSession | None:
        return await self.session.scalar(
            select(TrainingSession)
            .where(
                TrainingSession.account_id == account_id,
                TrainingSession.planned_workout_id == plan_id,
            )
            .with_for_update()
        )

    async def create_training_session(
        self,
        session_id: uuid.UUID,
        account_id: uuid.UUID,
        *,
        season_id: uuid.UUID,
        planned_workout_id: uuid.UUID | None,
        performed_on: date,
        name: str,
        activity_type: str,
        performance: dict[str, Any],
        note: str | None,
    ) -> TrainingSession:
        actual = TrainingSession(
            id=session_id,
            account_id=account_id,
            season_id=season_id,
            planned_workout_id=planned_workout_id,
            performed_on=performed_on,
            name=name,
            activity_type=activity_type,
            performance=performance,
            note=note,
        )
        self.session.add(actual)
        await self.session.flush()
        return actual

    async def get_training_session(
        self, account_id: uuid.UUID, session_id: uuid.UUID
    ) -> TrainingSession | None:
        return await self.session.scalar(
            select(TrainingSession).where(
                TrainingSession.account_id == account_id,
                TrainingSession.id == session_id,
            )
        )

    async def get_unplanned_session_for_update(
        self, account_id: uuid.UUID, session_id: uuid.UUID
    ) -> TrainingSession | None:
        return await self.session.scalar(
            select(TrainingSession)
            .where(
                TrainingSession.account_id == account_id,
                TrainingSession.id == session_id,
                TrainingSession.planned_workout_id.is_(None),
            )
            .with_for_update()
        )

    async def record_outcome(
        self,
        plan: PlannedWorkout,
        outcome: WorkoutOutcome | None,
        outcome_note: str | None,
    ) -> None:
        plan.outcome = outcome
        plan.outcome_note = outcome_note
        await self.session.flush([plan])

    async def update_training_session(
        self,
        actual: TrainingSession,
        *,
        performed_on: date,
        name: str,
        activity_type: str,
        performance: dict[str, Any],
        note: str | None,
    ) -> TrainingSession:
        actual.performed_on = performed_on
        actual.name = name
        actual.activity_type = activity_type
        actual.performance = performance
        actual.note = note
        await self.session.flush([actual])
        return actual

    async def delete_training_session(self, actual: TrainingSession) -> None:
        await self.session.delete(actual)
        await self.session.flush()

    async def delete(self, row: PlannedWorkout | PlannedRestDay) -> None:
        await self.session.delete(row)
        await self.session.flush()

    async def list_workouts(
        self, account_id: uuid.UUID, starts_on: date, ends_on: date
    ) -> list[tuple[PlannedWorkout, str, TrainingSession | None]]:
        rows = await self.session.execute(
            select(PlannedWorkout, HealthSeason.name, TrainingSession)
            .join(
                HealthSeason,
                (HealthSeason.account_id == PlannedWorkout.account_id)
                & (HealthSeason.id == PlannedWorkout.season_id),
            )
            .outerjoin(
                TrainingSession,
                (TrainingSession.account_id == PlannedWorkout.account_id)
                & (TrainingSession.planned_workout_id == PlannedWorkout.id),
            )
            .where(
                PlannedWorkout.account_id == account_id,
                PlannedWorkout.planned_on >= starts_on,
                PlannedWorkout.planned_on <= ends_on,
            )
            .order_by(PlannedWorkout.planned_on, PlannedWorkout.created_at)
        )
        return list(rows.tuples())

    async def list_rest(
        self, account_id: uuid.UUID, starts_on: date, ends_on: date
    ) -> list[tuple[PlannedRestDay, str]]:
        rows = await self.session.execute(
            select(PlannedRestDay, HealthSeason.name)
            .join(
                HealthSeason,
                (HealthSeason.account_id == PlannedRestDay.account_id)
                & (HealthSeason.id == PlannedRestDay.season_id),
            )
            .where(
                PlannedRestDay.account_id == account_id,
                PlannedRestDay.planned_on >= starts_on,
                PlannedRestDay.planned_on <= ends_on,
            )
            .order_by(PlannedRestDay.planned_on)
        )
        return list(rows.tuples())

    async def list_unplanned_sessions(
        self, account_id: uuid.UUID, starts_on: date, ends_on: date
    ) -> list[tuple[TrainingSession, str]]:
        rows = await self.session.execute(
            select(TrainingSession, HealthSeason.name)
            .join(
                HealthSeason,
                (HealthSeason.account_id == TrainingSession.account_id)
                & (HealthSeason.id == TrainingSession.season_id),
            )
            .where(
                TrainingSession.account_id == account_id,
                TrainingSession.planned_workout_id.is_(None),
                TrainingSession.performed_on >= starts_on,
                TrainingSession.performed_on <= ends_on,
            )
            .order_by(
                TrainingSession.performed_on,
                TrainingSession.created_at,
                TrainingSession.id,
            )
        )
        return list(rows.tuples())

    async def list_history_sessions(
        self, account_id: uuid.UUID, season_id: uuid.UUID | None
    ) -> list[tuple[TrainingSession, str, PlannedWorkout | None]]:
        query = (
            select(TrainingSession, HealthSeason.name, PlannedWorkout)
            .join(
                HealthSeason,
                (HealthSeason.account_id == TrainingSession.account_id)
                & (HealthSeason.id == TrainingSession.season_id),
            )
            .outerjoin(
                PlannedWorkout,
                (PlannedWorkout.account_id == TrainingSession.account_id)
                & (PlannedWorkout.id == TrainingSession.planned_workout_id),
            )
            .where(TrainingSession.account_id == account_id)
        )
        if season_id is not None:
            query = query.where(TrainingSession.season_id == season_id)
        rows = await self.session.execute(query)
        return list(rows.tuples())

    async def list_history_skips(
        self, account_id: uuid.UUID, season_id: uuid.UUID | None
    ) -> list[tuple[PlannedWorkout, str]]:
        query = (
            select(PlannedWorkout, HealthSeason.name)
            .join(
                HealthSeason,
                (HealthSeason.account_id == PlannedWorkout.account_id)
                & (HealthSeason.id == PlannedWorkout.season_id),
            )
            .where(
                PlannedWorkout.account_id == account_id,
                PlannedWorkout.outcome == "skipped",
            )
        )
        if season_id is not None:
            query = query.where(PlannedWorkout.season_id == season_id)
        rows = await self.session.execute(query)
        return list(rows.tuples())
