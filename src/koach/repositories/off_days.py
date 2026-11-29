"""Off days, one User's, and the lock planning shares with them (TDD R2 5.2)."""

from collections.abc import Sequence
from datetime import date

from sqlalchemy import text

from koach.models.off_days import OffDay
from koach.repositories.base import UserRepository

# A transaction-scoped lock keyed by the User and the date (D26). Held by
# Postgres, so it holds across connections and machines; a hash collision only
# makes two unrelated dates wait for each other.
_LOCK = text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))")


class OffDayRepository(UserRepository[OffDay]):
    model = OffDay

    async def lock_date(self, day: date) -> None:
        """Hold the User's lock on `day` until the transaction ends.

        Setting an off day and every planning write on that date take it before
        they check, so one of them always sees the other (constitution 3.4).
        """
        await self.session.execute(
            _LOCK, {"key": f"off_day:{self.user_id}:{day.isoformat()}"}
        )

    async def on(self, day: date) -> OffDay | None:
        return await self.session.scalar(self.select().where(OffDay.on_date == day))

    async def any_on(self, days: Sequence[date]) -> bool:
        """Whether any of these dates is an off day."""
        if not days:
            return False
        found = await self.session.scalar(
            self.select().where(OffDay.on_date.in_(days)).limit(1)
        )
        return found is not None

    async def between(self, start: date, end: date) -> Sequence[OffDay]:
        return (
            await self.session.scalars(
                self.select()
                .where(OffDay.on_date.between(start, end))
                .order_by(OffDay.on_date)
            )
        ).all()

    async def dates_between(self, start: date, end: date) -> frozenset[date]:
        return frozenset(o.on_date for o in await self.between(start, end))

    async def clear(self, day: date) -> None:
        """Soft-delete the date's off day; clearing again changes nothing."""
        if (row := await self.on(day)) is not None:
            await self.soft_delete(row.id)
