"""Transactional commands and queries for health seasons."""

from __future__ import annotations

from typing import TYPE_CHECKING

from koach.repositories.seasons import SeasonRepository

if TYPE_CHECKING:
    import uuid

    from sqlalchemy.ext.asyncio import AsyncSession

    from koach.dtos.seasons import GoalCreate, GoalUpdate, SeasonWrite
    from koach.models import Account, Goal, HealthSeason


class SeasonNotFoundError(LookupError):
    pass


class GoalNotFoundError(LookupError):
    pass


class SeasonService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.seasons = SeasonRepository(session)

    async def list_seasons(self, account: Account) -> list[HealthSeason]:
        return await self.seasons.list_seasons(account.id)

    async def get(self, account: Account, season_id: uuid.UUID) -> HealthSeason:
        season = await self.seasons.get(account.id, season_id)
        if season is None:
            raise SeasonNotFoundError
        return season

    async def get_current(self, account: Account) -> HealthSeason | None:
        return await self.seasons.get_current(account.id)

    async def list_goals(self, account: Account, season_id: uuid.UUID) -> list[Goal]:
        return await self.seasons.list_goals(account.id, season_id)

    async def create(self, account: Account, body: SeasonWrite) -> HealthSeason:
        try:
            season = await self.seasons.create(account.id, **body.model_dump())
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise
        return season

    async def update(
        self, account: Account, season_id: uuid.UUID, body: SeasonWrite
    ) -> HealthSeason:
        try:
            await self.seasons.lock_account(account.id)
            season = await self.get(account, season_id)
            updated = await self.seasons.update(season, **body.model_dump())
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise
        return updated

    async def create_goal(
        self, account: Account, season_id: uuid.UUID, body: GoalCreate
    ) -> Goal:
        try:
            await self.get(account, season_id)
            goal = await self.seasons.create_goal(
                account.id, season_id, **body.model_dump()
            )
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise
        return goal

    async def update_goal(
        self,
        account: Account,
        season_id: uuid.UUID,
        goal_id: uuid.UUID,
        body: GoalUpdate,
    ) -> Goal:
        try:
            await self.get(account, season_id)
            goal = await self.seasons.get_goal(account.id, season_id, goal_id)
            if goal is None:
                raise GoalNotFoundError
            fields = body.model_fields_set
            description = (
                body.description if "description" in fields else goal.description
            )
            assert description is not None
            strategy = body.strategy if "strategy" in fields else goal.strategy
            updated = await self.seasons.update_goal(
                goal,
                description=description,
                strategy=strategy,
            )
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise
        return updated

    async def select_current(
        self, account: Account, season_id: uuid.UUID
    ) -> HealthSeason:
        try:
            await self.seasons.lock_account(account.id)
            target = await self.seasons.get(account.id, season_id)
            if target is None:
                raise SeasonNotFoundError
            previous = await self.seasons.get_current(account.id)
            if previous is not None and previous.id != target.id:
                previous.is_current = False
                await self.session.flush([previous])
            if not target.is_current:
                target.is_current = True
                await self.session.flush([target])
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise
        return target
