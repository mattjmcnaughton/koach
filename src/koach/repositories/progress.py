"""The log habit progress reads, one User's, without deleted rows (TDD 7.1).

With the log come the User's off days over the same dates (TDD R2 5.2).

Each read covers a whole date span in one statement, so working out every
habit's progress and recent record costs the same few queries however many
habits and periods there are; on Neon each query is a round trip.
"""

from collections import defaultdict
from datetime import date
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from koach.domain.food import NUTRIENTS
from koach.domain.habit_progress import (
    DayTotalFact,
    DrinkFact,
    Log,
    MealFact,
    PortionFact,
    TrainingFact,
)
from koach.domain.seasons import ActivityType
from koach.models.entries import DAY_TOTALS, Entry, Measurement
from koach.models.food import Drink, Meal, Portion
from koach.models.training import TrainingSession
from koach.repositories.off_days import OffDayRepository


def _live(model, user_id: UUID, first: date, last: date):
    """Rows of `model` whose live entry is dated `first` to `last`."""
    return (
        select(model)
        .join(Entry, (Entry.id == model.id) & (Entry.user_id == model.user_id))
        .where(
            model.user_id == user_id,
            model.deleted_at.is_(None),
            Entry.deleted_at.is_(None),
            Entry.local_date.between(first, last),
        )
    )


def _values(row: object) -> dict:
    return {name: getattr(row, name) for name in NUTRIENTS}


async def log_between(
    session: AsyncSession, user_id: UUID, first: date, last: date
) -> Log:
    meals = (await session.scalars(_live(Meal, user_id, first, last))).all()
    portions: dict[UUID, list[PortionFact]] = defaultdict(list)
    if meals:
        rows = await session.scalars(
            select(Portion)
            .where(
                Portion.user_id == user_id,
                Portion.deleted_at.is_(None),
                Portion.meal_id.in_([m.id for m in meals]),
            )
            .order_by(Portion.meal_id, Portion.position)
        )
        for p in rows:
            portions[p.meal_id].append(PortionFact(p.labels, _values(p), p.estimated))
    drinks = (await session.scalars(_live(Drink, user_id, first, last))).all()
    totals = (
        await session.scalars(
            _live(Measurement, user_id, first, last).where(
                Measurement.kind.in_(DAY_TOTALS)
            )
        )
    ).all()
    # One statement for the entries counted by date: each finished training
    # session with its activity type (T13), and each reflection (T45).
    counted = (
        await session.execute(
            select(Entry.kind, Entry.local_date, TrainingSession.activity_type)
            .outerjoin(
                TrainingSession,
                (TrainingSession.id == Entry.id)
                & (TrainingSession.user_id == Entry.user_id)
                & TrainingSession.deleted_at.is_(None)
                # A session in progress counts once finished (T74).
                & TrainingSession.finished_at.is_not(None),
            )
            .where(
                Entry.user_id == user_id,
                Entry.deleted_at.is_(None),
                Entry.local_date.between(first, last),
                Entry.kind.in_(("training_session", "reflection")),
            )
        )
    ).all()
    return Log(
        training=[
            TrainingFact(row.local_date, row.activity_type)
            for row in counted
            if row.activity_type is not None
        ],
        meals=[
            MealFact(m.local_date, portions[m.id], _values(m), m.estimated)
            for m in meals
        ],
        drinks=[DrinkFact(d.local_date, d.calories, d.estimated) for d in drinks],
        day_totals=[
            DayTotalFact(t.local_date, t.kind, t.value, t.estimated)  # type: ignore[arg-type]
            for t in totals
        ],
        reflections=[row.local_date for row in counted if row.kind == "reflection"],
        off_days=await OffDayRepository(session, user_id).dates_between(first, last),
    )


async def session_dates(
    session: AsyncSession,
    user_id: UUID,
    first: date,
    last: date,
    activity_type: ActivityType | None = None,
) -> list[date]:
    """The date of each live, finished training session dated `first` to
    `last`, of one activity type or all (T87); one in progress counts once
    finished (T74)."""
    query = (
        select(Entry.local_date)
        .join(
            TrainingSession,
            (TrainingSession.id == Entry.id)
            & (TrainingSession.user_id == Entry.user_id),
        )
        .where(
            Entry.user_id == user_id,
            Entry.deleted_at.is_(None),
            TrainingSession.deleted_at.is_(None),
            TrainingSession.finished_at.is_not(None),
            Entry.local_date.between(first, last),
        )
    )
    if activity_type is not None:
        query = query.where(TrainingSession.activity_type == activity_type)
    return list((await session.scalars(query)).all())
