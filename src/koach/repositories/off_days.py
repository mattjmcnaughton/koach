"""Off days, one User's, and the locks planning shares with them (TDD R2 5.2).

A date is off by its own row, or else by the weekly rule applying then
(domain/off_days.py); the reads here answer with both.
"""

from collections.abc import Sequence
from datetime import date

from sqlalchemy import text

from koach.domain.off_days import WeeklyRule, is_off, off_dates, span
from koach.models.off_days import OffDay, WeeklyOffDays
from koach.repositories.base import UserRepository

# Transaction-scoped locks keyed by the User and the date (D26), or the User's
# weekly rule. Held by Postgres, so they hold across connections and machines;
# a hash collision only makes two unrelated keys wait for each other.
_LOCK = text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))")
_SHARED = text("SELECT pg_advisory_xact_lock_shared(hashtextextended(:key, 0))")


class WeeklyOffDaysRepository(UserRepository[WeeklyOffDays]):
    model = WeeklyOffDays

    async def rows(self) -> Sequence[WeeklyOffDays]:
        """The User's live rules, earliest first."""
        return (
            await self.session.scalars(self.select().order_by(WeeklyOffDays.starts_on))
        ).all()

    async def rules(self) -> list[WeeklyRule]:
        return [
            WeeklyRule(r.starts_on, frozenset(r.weekdays)) for r in await self.rows()
        ]


class OffDayRepository(UserRepository[OffDay]):
    model = OffDay

    def _key(self, scope: str) -> dict[str, str]:
        return {"key": f"off_day:{self.user_id}:{scope}"}

    async def lock_date(self, day: date) -> None:
        """Hold the User's lock on `day` until the transaction ends.

        Setting an off day and every planning write on that date take it before
        they check, so one of them always sees the other (constitution 3.4).
        It shares the weekly rule's lock first, so a rule change, which takes
        that lock alone (`lock_weekly`), waits for them and they for it.
        """
        await self.session.execute(_SHARED, self._key("weekly"))
        await self.session.execute(_LOCK, self._key(day.isoformat()))

    async def lock_weekly(self) -> None:
        """Hold the User's weekly rule alone until the transaction ends."""
        await self.session.execute(_LOCK, self._key("weekly"))

    async def on(self, day: date) -> OffDay | None:
        """The date's own row, off or ordinary."""
        return await self.session.scalar(self.select().where(OffDay.on_date == day))

    async def is_off(self, day: date) -> bool:
        own = await self.on(day)
        rules = await WeeklyOffDaysRepository(self.session, self.user_id).rules()
        return is_off(day, None if own is None else own.off, rules)

    async def any_on(self, days: Sequence[date]) -> bool:
        """Whether any of these dates is an off day."""
        if not days:
            return False
        return bool(await self._off_among(days))

    async def between(self, start: date, end: date) -> Sequence[OffDay]:
        """The dates' own rows, off or ordinary, by date."""
        return (
            await self.session.scalars(
                self.select()
                .where(OffDay.on_date.between(start, end))
                .order_by(OffDay.on_date)
            )
        ).all()

    async def dates_between(self, start: date, end: date) -> frozenset[date]:
        """The off days dated `start` to `end`, by their rows and the rule."""
        own = {r.on_date: r.off for r in await self.between(start, end)}
        rules = await WeeklyOffDaysRepository(self.session, self.user_id).rules()
        return off_dates(span(start, end), own, rules)

    async def _off_among(self, days: Sequence[date]) -> frozenset[date]:
        own = {
            r.on_date: r.off
            for r in await self.session.scalars(
                self.select().where(OffDay.on_date.in_(days))
            )
        }
        rules = await WeeklyOffDaysRepository(self.session, self.user_id).rules()
        return off_dates(days, own, rules)
