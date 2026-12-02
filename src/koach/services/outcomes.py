"""Outcomes of plan items (T15, PLAN-2 to PLAN-7, PLAN-11, D6, D13, TDD 5.5).

An outcome is the person's account of what became of a plan item: done,
partly done, skipped (with an optional reason) or replaced by an entry. It has
a source, taken from the actor (constitution 1.4). A plan item without one is
unrecorded, never skipped.

Recording writes only `outcomes`: never a plan item's date, name, activity or
targets (constitution 1.2). The services keep the date and time, which a
revision may change; koach_app's grants keep the rest.

Every write first locks the plan item FOR UPDATE, so two outcomes at once run
one after the other and the later is the current one; the one-live-outcome
index (U14) backs that up. Repeat-safe (constitution 3.4):
- setting an outcome the plan item already has changes nothing;
- clearing an outcome that is already clear changes nothing;
- `fulfil` runs inside the create of the entry that fulfils, which takes a
  client-chosen ID, so repeating that create returns the original entry and
  its outcome (services/training.py).

Deleting an entry removes the outcomes it made, in the same transaction, so
the plan item is unrecorded again (PLAN-5; services/entries.py). Clearing an
outcome leaves its entry in the log.

Agents record, change and clear outcomes as the person can, through the tool
catalog (services/tools/plans.py, ADR 0008), and the agent mode applies there.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from koach.domain.plans import OutcomeKind, outcome_problem
from koach.domain.training import ActivityType
from koach.errors import AppError, InvalidFieldError, NotFoundError
from koach.models.entries import Entry
from koach.models.plans import Outcome, PlanItem
from koach.repositories.entries import EntryRepository, in_progress
from koach.repositories.plans import OutcomeRepository, PlanItemRepository
from koach.services.unit_of_work import Actor


class PlanItemRecordedError(AppError):
    status_code = 409
    code = "plan_item_recorded"

    def __init__(self) -> None:
        super().__init__(
            "This plan item has an outcome, so it can't change. Clear the outcome"
            " first."
        )


async def locked_item(session: AsyncSession, user_id: UUID, item_id: UUID) -> PlanItem:
    item = await PlanItemRepository(session, user_id).locked(item_id)
    if item is None:
        raise NotFoundError()
    return item


def _check(
    item: PlanItem,
    outcome: OutcomeKind,
    entry_id: UUID | None,
    reason: str | None,
    field: str = "outcome",
) -> None:
    why = outcome_problem(
        item.kind, outcome, has_entry=entry_id is not None, has_reason=bool(reason)
    )
    if why is not None:
        raise InvalidFieldError(field, why)


async def unrecorded(session: AsyncSession, user_id: UUID, item_id: UUID) -> PlanItem:
    """The plan item, locked, refused if it already has an outcome."""
    item = await locked_item(session, user_id, item_id)
    if await OutcomeRepository(session, user_id).current(item_id) is not None:
        raise PlanItemRecordedError()
    return item


async def _insert(
    session: AsyncSession,
    actor: Actor,
    item: PlanItem,
    outcome: OutcomeKind,
    entry_id: UUID | None,
    reason: str | None,
) -> None:
    session.add(
        Outcome(
            id=uuid4(),
            user_id=actor.user_id,
            plan_item_id=item.id,
            outcome=outcome,
            reason=reason,
            entry_id=entry_id,
            source=actor.source,
            agent_id=actor.agent_id,
        )
    )
    await session.flush()


async def set_outcome(
    session: AsyncSession,
    actor: Actor,
    item_id: UUID,
    *,
    outcome: OutcomeKind,
    reason: str | None = None,
    entry_id: UUID | None = None,
) -> None:
    """Record or change a plan item's outcome; the same outcome changes nothing.

    `entry_id` names an entry already in the log, on any date (PLAN-6): the
    session that fulfils a planned workout, or what happened instead.
    """
    reason = (reason or "").strip() or None
    item = await locked_item(session, actor.user_id, item_id)
    _check(item, outcome, entry_id, reason)
    if entry_id is not None:
        # FOR SHARE: a delete of this entry waits, then clears this outcome.
        entry = await EntryRepository(session, actor.user_id).shared(entry_id)
        if entry is None or entry.kind != "training_session":
            raise InvalidFieldError("entry_id", "not a training session in your log")
        if await session.scalar(select(in_progress()).where(Entry.id == entry_id)):
            # Its Finish records the plan (T74); until then it isn't in the log.
            raise InvalidFieldError("entry_id", "that workout is still in progress")
    outcomes = OutcomeRepository(session, actor.user_id)
    current = await outcomes.current(item_id)
    if current is not None and (current.outcome, current.reason, current.entry_id) == (
        outcome,
        reason,
        entry_id,
    ):
        return
    await outcomes.clear(item_id)
    await _insert(session, actor, item, outcome, entry_id, reason)


async def clear_outcome(session: AsyncSession, actor: Actor, item_id: UUID) -> None:
    """Make a plan item unrecorded again; its entry stays in the log."""
    await locked_item(session, actor.user_id, item_id)
    await OutcomeRepository(session, actor.user_id).clear(item_id)


async def fulfil(
    session: AsyncSession,
    actor: Actor,
    item_id: UUID,
    entry_id: UUID,
    outcome: OutcomeKind = "done",
) -> None:
    """Record that a new entry fulfils an unrecorded plan item (D6, PLAN-4).

    Runs in the entry's own transaction. A plan item that already has an
    outcome is refused, so two Done taps on two devices make one session; the
    same outcome from this entry is a retry that overlapped the first, and
    changes nothing.
    """
    item = await PlanItemRepository(session, actor.user_id).locked(item_id)
    if item is None:
        raise InvalidFieldError("fulfils", "not a plan item in your plan")
    _check(item, outcome, entry_id, None, field="fulfils")
    current = await OutcomeRepository(session, actor.user_id).current(item_id)
    if current is not None:
        if (current.outcome, current.entry_id) == (outcome, entry_id):
            return
        raise PlanItemRecordedError()
    await _insert(session, actor, item, outcome, entry_id, None)


@dataclass(frozen=True)
class AutoFulfil:
    """What `fulfils: "auto"` made of a new session (D6, AGT-4)."""

    # The plan item marked done, with the actor as source.
    fulfilled: UUID | None = None
    # Unrecorded planned workouts the person may pick from, in one tap.
    choices: Sequence[UUID] = ()


async def fulfil_auto(
    session: AsyncSession,
    actor: Actor,
    entry_id: UUID,
    day: date,
    activity_type: ActivityType,
) -> AutoFulfil:
    """Mark the one unrecorded planned workout of the session's type done.

    Two or more mark none and are offered as a choice. A session of type
    `other` is never marked, because `other` covers different activities, so
    its matches are offered too. A match that another write records first is
    no longer a match, so the session is recorded either way.
    """
    items = PlanItemRepository(session, actor.user_id)
    found = await items.unrecorded_workouts(day, activity_type)
    if activity_type == "other" or len(found) != 1:
        return AutoFulfil(choices=found)
    # Locked, then asked again: a write that got there first may have recorded,
    # moved, retyped or removed it.
    item = await items.locked(found[0])
    if item is None or item.id not in await items.unrecorded_workouts(
        day, activity_type
    ):
        return AutoFulfil()
    await _insert(session, actor, item, "done", entry_id, None)
    return AutoFulfil(fulfilled=item.id)


async def rest_to_replace(
    session: AsyncSession, user_id: UUID, day: date
) -> UUID | None:
    """Unrecorded planned rest on `day`, which a session there may have replaced.

    PLAN-11: Koach offers "Planned rest: mark as replaced?" and assumes
    nothing; the person's tap records it, with the person as source.
    """
    rest = await PlanItemRepository(session, user_id).rest_on(day)
    if rest is None:
        return None
    if await OutcomeRepository(session, user_id).current(rest.id) is not None:
        return None
    return rest.id
