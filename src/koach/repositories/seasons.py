"""Owner-scoped season persistence without transaction ownership."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import select

from koach.models import Account, Goal, HealthSeason

if TYPE_CHECKING:
    import uuid
    from datetime import date

    from sqlalchemy.ext.asyncio import AsyncSession


class SeasonRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_seasons(self, account_id: uuid.UUID) -> list[HealthSeason]:
        return list(
            await self.session.scalars(
                select(HealthSeason)
                .where(HealthSeason.account_id == account_id)
                .order_by(HealthSeason.starts_on.desc(), HealthSeason.created_at.desc())
            )
        )

    async def get(
        self, account_id: uuid.UUID, season_id: uuid.UUID
    ) -> HealthSeason | None:
        return await self.session.scalar(
            select(HealthSeason).where(
                HealthSeason.account_id == account_id,
                HealthSeason.id == season_id,
            )
        )

    async def get_current(self, account_id: uuid.UUID) -> HealthSeason | None:
        return await self.session.scalar(
            select(HealthSeason).where(
                HealthSeason.account_id == account_id,
                HealthSeason.is_current.is_(True),
            )
        )

    async def lock_account(self, account_id: uuid.UUID) -> Account:
        account = await self.session.scalar(
            select(Account).where(Account.id == account_id).with_for_update()
        )
        if account is None:
            raise LookupError("account not found")
        return account

    async def create(
        self,
        account_id: uuid.UUID,
        *,
        name: str,
        starts_on: date,
        ends_on: date | None,
    ) -> HealthSeason:
        season = HealthSeason(
            account_id=account_id,
            name=name,
            starts_on=starts_on,
            ends_on=ends_on,
        )
        self.session.add(season)
        await self.session.flush()
        return season

    async def update(
        self,
        season: HealthSeason,
        *,
        name: str,
        starts_on: date,
        ends_on: date | None,
    ) -> HealthSeason:
        season.name = name
        season.starts_on = starts_on
        season.ends_on = ends_on
        await self.session.flush([season])
        return season

    async def list_goals(
        self, account_id: uuid.UUID, season_id: uuid.UUID
    ) -> list[Goal]:
        return list(
            await self.session.scalars(
                select(Goal)
                .where(
                    Goal.account_id == account_id,
                    Goal.season_id == season_id,
                )
                .order_by(Goal.created_at, Goal.id)
            )
        )

    async def get_goal(
        self, account_id: uuid.UUID, season_id: uuid.UUID, goal_id: uuid.UUID
    ) -> Goal | None:
        return await self.session.scalar(
            select(Goal).where(
                Goal.account_id == account_id,
                Goal.season_id == season_id,
                Goal.id == goal_id,
            )
        )

    async def create_goal(
        self,
        account_id: uuid.UUID,
        season_id: uuid.UUID,
        *,
        description: str,
        strategy: str | None,
    ) -> Goal:
        goal = Goal(
            account_id=account_id,
            season_id=season_id,
            description=description,
            strategy=strategy,
        )
        self.session.add(goal)
        await self.session.flush()
        return goal

    async def update_goal(
        self,
        goal: Goal,
        *,
        description: str | None,
        strategy: str | None,
        fields: set[str],
    ) -> Goal:
        if "description" in fields:
            assert description is not None
            goal.description = description
        if "strategy" in fields:
            goal.strategy = strategy
        await self.session.flush([goal])
        return goal
