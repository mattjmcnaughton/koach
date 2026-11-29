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

Agents read, preview, set and clear off days as the person can, through the
tool catalog (services/tools/off_days.py, ADR 0008), passing the IDs they read
with the preview; the agent mode applies there.
"""

from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import date
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from koach.models.off_days import OffDay
from koach.models.plans import PlanItem
from koach.repositories.off_days import OffDayRepository
from koach.repositories.plans import (
    OutcomeRepository,
    PlanItemRepository,
    PlannedWorkoutRepository,
)
from koach.services.confirmations import Preview, confirm
from koach.services.plans import remove_item
from koach.services.unit_of_work import Actor, unit_of_work


@dataclass(frozen=True)
class OffDayPreview:
    """What setting `on_date` off would remove; `off_day` when it already is."""

    on_date: date
    off_day: OffDay | None
    removes: Preview


async def _unrecorded(
    session: AsyncSession, user_id: UUID, items: Sequence[PlanItem]
) -> Preview:
    """The date's plan items without an outcome, one line each."""
    recorded = await OutcomeRepository(session, user_id).for_items(
        [i.id for i in items]
    )
    removable = [i for i in items if i.id not in recorded]
    workouts = await PlannedWorkoutRepository(session, user_id).for_items(
        [i.id for i in removable]
    )

    def line(item: PlanItem) -> str:
        if item.kind == "rest":
            return "Planned rest"
        name = workouts[item.id].name
        return name if item.local_time is None else f"{name} · {item.local_time:%H:%M}"

    return Preview([line(i) for i in removable], [i.id for i in removable])


async def read_off_days(
    sessions: async_sessionmaker[AsyncSession], user_id: UUID, start: date, end: date
) -> Sequence[OffDay]:
    """The User's off days dated `start` to `end`, by date."""
    async with sessions() as session:
        return await OffDayRepository(session, user_id).between(start, end)


async def preview_off_day(
    sessions: async_sessionmaker[AsyncSession], user_id: UUID, day: date
) -> OffDayPreview:
    """What making `day` an off day would remove: its unrecorded plan items."""
    async with sessions() as session:
        off_day = await OffDayRepository(session, user_id).on(day)
        items = await PlanItemRepository(session, user_id).between(day, day)
        return OffDayPreview(day, off_day, await _unrecorded(session, user_id, items))


async def set_off_day(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    day: date,
    *,
    remove_plan_item_ids: Collection[UUID],
) -> tuple[OffDay, Sequence[UUID]]:
    """Make `day` an off day, removing the unrecorded plan items its preview listed.

    Returns the off day and the plan items this call removed: none on a
    repeat. `remove_plan_item_ids` is the preview's basis. When the date's unrecorded
    plan items are no longer exactly those, this is `409 changed_since_listed`
    and nothing changes (5.7).
    """
    async with unit_of_work(actor, sessions) as session:
        off_days = OffDayRepository(session, actor.user_id)
        await off_days.lock_date(day)
        existing = await off_days.on(day)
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
            existing = await off_days.create(uuid4(), on_date=day)
        return existing, current.basis


async def clear_off_day(
    sessions: async_sessionmaker[AsyncSession], actor: Actor, day: date
) -> None:
    """Make `day` an ordinary date again; nothing removed comes back."""
    async with unit_of_work(actor, sessions) as session:
        off_days = OffDayRepository(session, actor.user_id)
        await off_days.lock_date(day)
        await off_days.clear(day)
