"""Off days (T42, PLAN-1, PLAN-8 to PLAN-10, TDD R2 5.2, D26).

An off day is a date the person sets aside from the season: day habits read
off and are not judged, and nothing can be planned on it (services/plans.py).
Entries recorded on it stay in the log and count toward week habits
(domain/habit_progress.py).

Setting one on a date with unrecorded plan items, planned rest included
(PLAN-10), removes them in the same step, through a confirmation (5.7,
services/confirmations.py): the preview lists them, and the set names what it
listed. Plan items with outcomes stay. Every write is one transaction through
`unit_of_work`, so it and its audit rows commit together. Repeat-safe
(constitution 3.4):
- setting a date that is already off returns that off day and removes nothing,
  unless a plan item there became unrecorded since (its outcome was cleared):
  then the set confirms and removes it like any other;
- clearing a date that is not off changes nothing. Clearing brings back none
  of what setting removed.

Setting takes the User's advisory lock on the date first, as every planning
write does, so planning on the date and setting it off never both succeed,
and two sets at once leave one off day (D26); the one-per-date index (U14)
backs that up. It then locks the date's plan items, so no outcome can be
recorded on one between the check and the removal.

Weekly off days (domain/off_days.py) are a rule: the weekdays that are off
from the day it is set, so earlier dates keep the rule that applied then.
Setting it works as setting an off day does, across every coming date it
makes off: the preview lists their unrecorded plan items, and the set removes
what it listed. A date's own row beats the rule. Clearing a weekly off day
stores the date as ordinary (training on a Sunday anyway), and setting it off
again removes that. Changing the rule takes the weekly lock alone, while every
date lock shares it, so no plan lands on a date the rule is making off.

Agents read, preview, set and clear off days as the person can, through the
tool catalog (services/tools/off_days.py, ADR 0008), passing the IDs they read
with the preview; the agent mode applies there.
"""

from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from koach.domain.dates import local_date
from koach.domain.off_days import WeeklyRule, rule_on, span, weekly_on
from koach.errors import NotFoundError
from koach.models.off_days import WeeklyOffDays
from koach.models.plans import PlanItem
from koach.repositories.off_days import OffDayRepository, WeeklyOffDaysRepository
from koach.repositories.plans import (
    OutcomeRepository,
    PlanItemRepository,
    PlannedWorkoutRepository,
)
from koach.repositories.profiles import ProfileRepository
from koach.services import seasons
from koach.services.confirmations import Preview, confirm
from koach.services.plans import remove_item
from koach.services.unit_of_work import Actor, unit_of_work


@dataclass(frozen=True)
class SetOff:
    """An off day: set on its own, or `weekly`, by the rule set at `set_at`."""

    on_date: date
    set_at: datetime
    weekly: bool


@dataclass(frozen=True)
class OffDayPreview:
    """What setting `on_date` off would remove; `off_day` when it already is."""

    on_date: date
    off_day: SetOff | None
    removes: Preview


@dataclass(frozen=True)
class Weekly:
    """The weekly rule now: its weekdays (1 = Monday), and when it was set."""

    weekdays: list[int]
    set_at: datetime | None


@dataclass(frozen=True)
class WeeklyPreview:
    weekdays: list[int]
    removes: Preview


async def _unrecorded(
    session: AsyncSession,
    user_id: UUID,
    items: Sequence[PlanItem],
    *,
    dated: bool = False,
) -> Preview:
    """The plan items without an outcome, one line each, dated when asked."""
    recorded = await OutcomeRepository(session, user_id).for_items(
        [i.id for i in items]
    )
    removable = [i for i in items if i.id not in recorded]
    workouts = await PlannedWorkoutRepository(session, user_id).for_items(
        [i.id for i in removable]
    )

    def line(item: PlanItem) -> str:
        if item.kind == "rest":
            named = "Planned rest"
        else:
            name = workouts[item.id].name
            named = (
                name if item.local_time is None else f"{name} · {item.local_time:%H:%M}"
            )
        return f"{named} · {item.local_date:%a %-d %b}" if dated else named

    return Preview([line(i) for i in removable], [i.id for i in removable])


def _rule_rows(rows: Sequence[WeeklyOffDays]) -> list[WeeklyRule]:
    return [WeeklyRule(r.starts_on, frozenset(r.weekdays)) for r in rows]


def _set_at(day: date, rows: Sequence[WeeklyOffDays]) -> datetime:
    """When the rule making `day` off was set."""
    applying = rule_on(day, _rule_rows(rows))
    assert applying is not None
    return next(r.created_at for r in rows if r.starts_on == applying.starts_on)


async def _off(session: AsyncSession, user_id: UUID, day: date) -> SetOff | None:
    own = await OffDayRepository(session, user_id).on(day)
    if own is not None:
        return SetOff(day, own.created_at, weekly=False) if own.off else None
    rows = await WeeklyOffDaysRepository(session, user_id).rows()
    if weekly_on(day, _rule_rows(rows)):
        return SetOff(day, _set_at(day, rows), weekly=True)
    return None


async def _today(session: AsyncSession, user_id: UUID) -> date:
    profile = await ProfileRepository(session, user_id).current()
    if profile is None:
        raise NotFoundError("This account has no profile yet. Sign in again.")
    return local_date(seasons.now(), profile.time_zone)


async def read_off_days(
    sessions: async_sessionmaker[AsyncSession], user_id: UUID, start: date, end: date
) -> list[SetOff]:
    """The User's off days dated `start` to `end`, by date, weekly ones included."""
    async with sessions() as session:
        own = {
            r.on_date: r
            for r in await OffDayRepository(session, user_id).between(start, end)
        }
        rows = await WeeklyOffDaysRepository(session, user_id).rows()
        rules = _rule_rows(rows)
        found = []
        for day in span(start, end):
            if (row := own.get(day)) is not None:
                if row.off:
                    found.append(SetOff(day, row.created_at, weekly=False))
            elif weekly_on(day, rules):
                found.append(SetOff(day, _set_at(day, rows), weekly=True))
        return found


async def preview_off_day(
    sessions: async_sessionmaker[AsyncSession], user_id: UUID, day: date
) -> OffDayPreview:
    """What making `day` an off day would remove: its unrecorded plan items."""
    async with sessions() as session:
        off_day = await _off(session, user_id, day)
        items = await PlanItemRepository(session, user_id).between(day, day)
        return OffDayPreview(day, off_day, await _unrecorded(session, user_id, items))


async def set_off_day(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    day: date,
    *,
    remove_plan_item_ids: Collection[UUID],
) -> tuple[SetOff, Sequence[UUID]]:
    """Make `day` an off day, removing the unrecorded plan items its preview listed.

    Returns the off day and the plan items this call removed: none on a
    repeat. `remove_plan_item_ids` is the preview's basis. When the date's unrecorded
    plan items are no longer exactly those, this is `409 changed_since_listed`
    and nothing changes (5.7). On a weekly off day stored as ordinary, it
    removes that, so the rule applies again.
    """
    async with unit_of_work(actor, sessions) as session:
        off_days = OffDayRepository(session, actor.user_id)
        await off_days.lock_date(day)
        existing = await _off(session, actor.user_id, day)
        items = await PlanItemRepository(session, actor.user_id).on_locked(day)
        current = await _unrecorded(session, actor.user_id, items)
        if existing is not None and not current.basis:
            # A repeat: planning is refused on it, so nothing is left to remove.
            return existing, []
        confirm(remove_plan_item_ids, current)
        removing = set(current.basis)
        for item in items:
            if item.id in removing:
                await remove_item(session, actor.user_id, item)
        if existing is None:
            if (ordinary := await off_days.on(day)) is not None:
                await off_days.soft_delete(ordinary.id)
            existing = await _off(session, actor.user_id, day)
            if existing is None:
                row = await off_days.create(uuid4(), on_date=day)
                existing = SetOff(day, row.created_at, weekly=False)
        return existing, current.basis


async def clear_off_day(
    sessions: async_sessionmaker[AsyncSession], actor: Actor, day: date
) -> None:
    """Make `day` an ordinary date again; nothing removed comes back.

    A weekly off day is stored as ordinary, so the rule skips it.
    """
    async with unit_of_work(actor, sessions) as session:
        off_days = OffDayRepository(session, actor.user_id)
        await off_days.lock_date(day)
        own = await off_days.on(day)
        if own is not None:
            if not own.off:
                return
            await off_days.soft_delete(own.id)
        rules = await WeeklyOffDaysRepository(session, actor.user_id).rules()
        if weekly_on(day, rules):
            await off_days.create(uuid4(), on_date=day, off=False)


async def read_weekly_off_days(
    sessions: async_sessionmaker[AsyncSession], user_id: UUID
) -> Weekly:
    """The weekly rule applying from today on; none set is no weekdays."""
    async with sessions() as session:
        return await _weekly(session, user_id)


async def _weekly(session: AsyncSession, user_id: UUID) -> Weekly:
    rows = await WeeklyOffDaysRepository(session, user_id).rows()
    if not rows:
        return Weekly([], None)
    return Weekly(sorted(rows[-1].weekdays), rows[-1].created_at)


async def _coming(
    session: AsyncSession, user_id: UUID, weekdays: Collection[int], *, locked: bool
) -> Preview:
    """Unrecorded plan items from today on, on the weekdays that are not
    stored as ordinary: what making those weekdays off removes."""
    today = await _today(session, user_id)
    plans = PlanItemRepository(session, user_id)
    items = await plans.between(today, date.max)
    if locked:
        items = await plans.locked_many([i.id for i in items])
    own = {
        r.on_date: r.off
        for r in await OffDayRepository(session, user_id).between(today, date.max)
    }
    hit = [
        i
        for i in items
        if i.local_date.isoweekday() in weekdays and own.get(i.local_date) is not False
    ]
    return await _unrecorded(session, user_id, hit, dated=True)


async def preview_weekly_off_days(
    sessions: async_sessionmaker[AsyncSession], user_id: UUID, weekdays: Collection[int]
) -> WeeklyPreview:
    """What making these weekdays off from today would remove."""
    async with sessions() as session:
        return WeeklyPreview(
            sorted(set(weekdays)),
            await _coming(session, user_id, set(weekdays), locked=False),
        )


async def set_weekly_off_days(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    weekdays: Collection[int],
    *,
    remove_plan_item_ids: Collection[UUID],
) -> tuple[Weekly, Sequence[UUID]]:
    """Make these weekdays off days from today on, removing what the preview listed.

    Setting the weekdays already set removes nothing and changes nothing.
    Dates before today keep the rule that applied then.
    """
    wanted = set(weekdays)
    async with unit_of_work(actor, sessions) as session:
        await OffDayRepository(session, actor.user_id).lock_weekly()
        current = await _coming(session, actor.user_id, wanted, locked=True)
        before = await _weekly(session, actor.user_id)
        if set(before.weekdays) == wanted and not current.basis:
            return before, []
        confirm(remove_plan_item_ids, current)
        removing = set(current.basis)
        for item in await PlanItemRepository(session, actor.user_id).locked_many(
            list(removing)
        ):
            await remove_item(session, actor.user_id, item)
        if set(before.weekdays) != wanted:
            today = await _today(session, actor.user_id)
            rules = WeeklyOffDaysRepository(session, actor.user_id)
            for row in await rules.rows():
                if row.starts_on >= today:
                    await rules.soft_delete(row.id)
            await rules.create(uuid4(), starts_on=today, weekdays=sorted(wanted))
        return await _weekly(session, actor.user_id), current.basis
