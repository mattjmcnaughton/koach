"""Entries and measurements: record, edit, delete and read the log (T11, TDD 5.3).

Every write is one transaction through `unit_of_work`, so it and its audit rows
commit together (ADR 0005), and takes its source from the actor, never from
the request (constitution 1.4). An entry needs only its kind, date and source;
every value is optional (1.8) and absent means unknown, never zero (1.1).

Repeat-safe (constitution 3.4):
- recording takes a client-chosen ID, so repeating it returns the original
  entry, and the same ID with different input is a conflict;
- steps and sleep are a day's total (LOG-5): recording one for a date that
  has one replaces it, through any interface. The earlier entry is
  soft-deleted, so the audit log keeps it, and an advisory lock makes two at
  once replace one another instead of leaving two;
- editing sets the given values, so setting them again changes nothing;
- deleting again changes nothing.

Agents (constitution 4.1, AGT-8, ADR 0008): an agent may record, edit and
delete any of the User's entries, the person's too, as the agent mode allows;
the catalog's write wrapper enforces the mode, not these operations. An edit
keeps the entry's source, and the audit log names who made it (1.4).
Estimate marks follow `domain.estimates`: an agent's write never clears one.
"""

from collections.abc import Collection, Sequence
from dataclasses import dataclass, field
from datetime import date, time
from decimal import Decimal
from enum import Enum
from typing import Final
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from koach.domain.estimates import marks_after
from koach.domain.measurements import MeasurementUnit, metric_value
from koach.errors import AppError, ErrorDetail, NotFoundError
from koach.models.entries import (
    DAY_TOTALS,
    MEASUREMENT_ESTIMABLE,
    Entry,
    Measurement,
    MeasurementKind,
)
from koach.models.food import Drink, Meal, Portion
from koach.models.reflections import Reflection
from koach.repositories.entries import (
    EntryRepository,
    MeasurementRepository,
    ReflectionRepository,
)
from koach.repositories.food import (
    DrinkRepository,
    MealRepository,
    PortionRepository,
    soft_delete_food,
)
from koach.repositories.plans import OutcomeRepository
from koach.repositories.training import (
    RecordedSetRepository,
    RunSplitRepository,
    TrainingSessionRepository,
)
from koach.services.api_keys import agent_names
from koach.services.unit_of_work import Actor, unit_of_work


class _Keep(Enum):
    KEEP = "keep"


KEEP: Final = _Keep.KEEP
"""An edit argument left as KEEP leaves that field as it is; None clears it."""


@dataclass(frozen=True)
class Quantity:
    """A number as given, with its unit, such as 185.4 lb."""

    value: Decimal
    unit: MeasurementUnit


@dataclass(frozen=True)
class RecordedEntry:
    """An entry with its kind's values, set for its kind only."""

    entry: Entry
    measurement: Measurement | None
    meal: Meal | None = None
    portions: list[Portion] = field(default_factory=list)
    drink: Drink | None = None
    # The agent that recorded it, by name: Koach, or an external agent's API
    # key name (LOG-2). Set where entries are read.
    agent_name: str | None = None
    reflection: Reflection | None = None


class NotAMeasurementError(AppError):
    status_code = 409
    code = "not_a_measurement"

    def __init__(self) -> None:
        super().__init__("This entry is not a measurement.")


class InvalidValueError(AppError):
    """A value its kind can't hold, such as 25 hours of sleep or steps in lb."""

    status_code = 422
    code = "validation_failed"

    def __init__(self, problem: str) -> None:
        super().__init__(
            "The request is not valid.", [ErrorDetail(field="value", problem=problem)]
        )


def _metric(kind: MeasurementKind, quantity: Quantity | None) -> Decimal | None:
    if quantity is None:
        return None
    try:
        return metric_value(kind, quantity.value, quantity.unit)
    except ValueError as error:
        raise InvalidValueError(str(error)) from error


def _marks(marked: Collection[str]) -> Collection[str]:
    unknown = set(marked) - set(MEASUREMENT_ESTIMABLE)
    if unknown:
        raise ValueError(f"not an estimable measurement column: {sorted(unknown)}")
    return marked


async def _soft_delete(session: AsyncSession, user_id: UUID, entry_id: UUID) -> None:
    """Soft-delete an entry, its kind's values and the outcomes it made (PLAN-5).

    The entry row goes first: its lock waits for an outcome write that holds it
    FOR SHARE (services/outcomes.py), so the clear below sees that outcome.
    """
    await EntryRepository(session, user_id).soft_delete(entry_id)
    await MeasurementRepository(session, user_id).soft_delete(entry_id)
    await ReflectionRepository(session, user_id).soft_delete(entry_id)
    await soft_delete_food(session, user_id, entry_id)
    await RecordedSetRepository(session, user_id).soft_delete_for_session(entry_id)
    await RunSplitRepository(session, user_id).soft_delete_for_session(entry_id)
    await TrainingSessionRepository(session, user_id).soft_delete(entry_id)
    await OutcomeRepository(session, user_id).clear_for_entry(entry_id)


async def record_measurement(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    *,
    entry_id: UUID,
    kind: MeasurementKind,
    local_date: date,
    local_time: time | None = None,
    quantity: Quantity | None = None,
    estimated: Collection[str] = (),
) -> RecordedEntry:
    """Record a measurement entry; the quantity is stored in metric.

    `estimated` names the values an agent estimated; a person's are never
    marked. For steps and sleep, a live entry of that kind on the date is
    replaced.
    """
    value = _metric(kind, quantity)
    marks = marks_after(
        (), {"value": value}, _marks(estimated), by_person=actor.source == "person"
    )
    async with unit_of_work(actor, sessions) as session:
        entries = EntryRepository(session, actor.user_id)
        measurements = MeasurementRepository(session, actor.user_id)
        if kind in DAY_TOTALS:
            await measurements.lock_day_total(kind, local_date)
            # A repeat of an ID already recorded is answered by create, never
            # replaced; checked under the lock, so a concurrent repeat is too.
            current = await measurements.day_total(kind, local_date)
            if current is not None and not await entries.recorded(entry_id):
                await _soft_delete(session, actor.user_id, current.id)
        entry = await entries.create(
            entry_id,
            kind="measurement",
            local_date=local_date,
            local_time=local_time,
            source=actor.source,
            agent_id=actor.agent_id,
        )
        measurement = await measurements.create(
            entry_id,
            kind=kind,
            local_date=local_date,
            value=value,
            estimated=sorted(marks),
        )
    return RecordedEntry(entry, measurement)


async def edit_measurement(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    entry_id: UUID,
    *,
    local_date: date | _Keep = KEEP,
    local_time: time | None | _Keep = KEEP,
    quantity: Quantity | None | _Keep = KEEP,
    estimated: Collection[str] = (),
) -> RecordedEntry:
    """Set a measurement entry's date, time or value; KEEP leaves one as it is.

    A quantity of None sets the value to absent. Moving a day total onto a
    date that has one is a conflict.
    """
    marked = _marks(estimated)
    async with unit_of_work(actor, sessions) as session:
        entries = EntryRepository(session, actor.user_id)
        measurements = MeasurementRepository(session, actor.user_id)
        entry = await entries.get(entry_id)
        if entry is None:
            raise NotFoundError()
        measurement = await measurements.get(entry_id)
        if measurement is None:
            raise NotAMeasurementError()
        entry_changes = {
            name: value
            for name, value in (("local_date", local_date), ("local_time", local_time))
            if value is not KEEP
        }
        # The entry's new date reaches the measurement through its foreign key.
        await entries.update(entry_id, **entry_changes)
        written: dict[str, object] = (
            {} if quantity is KEEP else {"value": _metric(measurement.kind, quantity)}
        )
        marks = marks_after(
            measurement.estimated, written, marked, by_person=actor.source == "person"
        )
        if set(marks) != set(measurement.estimated):
            written["estimated"] = sorted(marks)
        await measurements.update(entry_id, **written)
        await session.refresh(measurement)
    return RecordedEntry(entry, measurement)


async def delete_entry(
    sessions: async_sessionmaker[AsyncSession], actor: Actor, entry_id: UUID
) -> None:
    """Soft-delete an entry and its kind's values; deleting again does nothing.

    An entry that is already deleted, or not the User's, is answered the same
    way, so the answer reveals nothing about another User's IDs.
    """
    async with unit_of_work(actor, sessions) as session:
        entries = EntryRepository(session, actor.user_id)
        entry = await entries.get(entry_id)
        if entry is None:
            return
        await _soft_delete(session, actor.user_id, entry_id)


async def get_entry(
    sessions: async_sessionmaker[AsyncSession], user_id: UUID, entry_id: UUID
) -> RecordedEntry:
    async with sessions() as session:
        entry = await EntryRepository(session, user_id).get(entry_id)
        if entry is None:
            raise NotFoundError()
        measurement = await MeasurementRepository(session, user_id).get(entry_id)
        meal = await MealRepository(session, user_id).get(entry_id)
        portions = await PortionRepository(session, user_id).for_meals([entry_id])
        drink = await DrinkRepository(session, user_id).get(entry_id)
        reflection = await ReflectionRepository(session, user_id).get(entry_id)
        names = await agent_names(
            session, user_id, {entry.agent_id} if entry.agent_id else set()
        )
    return RecordedEntry(
        entry,
        measurement,
        meal,
        portions[entry_id],
        drink,
        names.get(entry.agent_id) if entry.agent_id else None,
        reflection,
    )


async def list_entries(
    sessions: async_sessionmaker[AsyncSession],
    user_id: UUID,
    start: date,
    end: date,
    measurement_kind: MeasurementKind | None = None,
    limit: int | None = None,
) -> list[RecordedEntry]:
    """The User's live entries dated `start` to `end`, oldest first (LOG-1):
    only measurements of `measurement_kind` and the newest `limit`, if given."""
    async with sessions() as session:
        entries = await EntryRepository(session, user_id).between(
            start, end, measurement_kind, limit
        )
        return await recorded_entries(session, user_id, entries)


async def recorded_entries(
    session: AsyncSession, user_id: UUID, entries: Sequence[Entry]
) -> list[RecordedEntry]:
    """`entries` with their kinds' values, in the order given."""
    ids = [entry.id for entry in entries]
    measurements = await MeasurementRepository(session, user_id).for_entries(ids)
    meals = await MealRepository(session, user_id).for_entries(ids)
    portions = await PortionRepository(session, user_id).for_meals(list(meals))
    drinks = await DrinkRepository(session, user_id).for_entries(ids)
    reflections = await ReflectionRepository(session, user_id).for_entries(ids)
    names = await agent_names(
        session, user_id, {e.agent_id for e in entries if e.agent_id}
    )
    return [
        RecordedEntry(
            entry,
            measurements.get(entry.id),
            meals.get(entry.id),
            portions.get(entry.id, []),
            drinks.get(entry.id),
            names.get(entry.agent_id) if entry.agent_id else None,
            reflections.get(entry.id),
        )
        for entry in entries
    ]
