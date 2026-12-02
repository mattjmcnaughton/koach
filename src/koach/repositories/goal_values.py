"""Goal values, and the series each goal's status reads, of one User (TDD 7.2).

Each series read covers every goal at once in one statement, so the Season
screen's goal status costs the same few queries however many goals the season
has; on Neon each query is a round trip.
"""

from collections import defaultdict
from collections.abc import Sequence
from datetime import date
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from koach.domain.goal_status import DayValue, RunFact, SetFact
from koach.models.entries import Entry, Measurement
from koach.models.goal_values import GoalValue
from koach.models.training import RecordedSet, TrainingSession
from koach.repositories.base import UserRepository


class GoalValueRepository(UserRepository[GoalValue]):
    model = GoalValue

    async def recorded(self, value_id: UUID) -> bool:
        """Whether this User ever recorded this ID, deleted or not."""
        found = await self.session.scalar(
            select(GoalValue.id).where(
                GoalValue.id == value_id, GoalValue.user_id == self.user_id
            )
        )
        return found is not None

    async def on(self, goal_id: UUID, day: date) -> GoalValue | None:
        return await self.session.scalar(
            self.select().where(GoalValue.goal_id == goal_id, GoalValue.on_date == day)
        )

    async def newest_first(self, goal_id: UUID) -> Sequence[GoalValue]:
        return (
            await self.session.scalars(
                self.select()
                .where(GoalValue.goal_id == goal_id)
                .order_by(GoalValue.on_date.desc())
            )
        ).all()

    async def for_goals(self, goals: Sequence[UUID]) -> dict[UUID, list[DayValue]]:
        """Each goal's live values, oldest first; never estimates."""
        found: dict[UUID, list[DayValue]] = defaultdict(list)
        if goals:
            rows = await self.session.execute(
                select(GoalValue.goal_id, GoalValue.on_date, GoalValue.value)
                .where(
                    GoalValue.user_id == self.user_id,
                    GoalValue.deleted_at.is_(None),
                    GoalValue.goal_id.in_(goals),
                )
                .order_by(GoalValue.on_date)
            )
            for goal_id, day, value in rows:
                found[goal_id].append(DayValue(day, value))
        return found


async def body_weights(
    session: AsyncSession, user_id: UUID, first: date, last: date
) -> list[DayValue]:
    """Known weigh-ins dated `first` to `last`, kg, in the log's order (LOG-1).

    The log's order is by date, then time of day with untimed entries last,
    then when recorded, so the last of a day is that day's latest (LOG-5).
    """
    rows = await session.execute(
        select(Entry.local_date, Measurement.value, Measurement.estimated)
        .join(
            Measurement,
            (Measurement.id == Entry.id) & (Measurement.user_id == Entry.user_id),
        )
        .where(
            Entry.user_id == user_id,
            Entry.deleted_at.is_(None),
            Measurement.deleted_at.is_(None),
            Measurement.kind == "body_weight",
            Measurement.value.is_not(None),
            Entry.local_date.between(first, last),
        )
        .order_by(
            Entry.local_date,
            Entry.local_time.nulls_last(),
            Entry.created_at,
            Entry.id,
        )
    )
    return [
        DayValue(day, value, "value" in estimated) for day, value, estimated in rows
    ]


async def latest_body_weight(
    session: AsyncSession, user_id: UUID, on_or_before: date
) -> DayValue | None:
    """The last known weigh-in dated on or before `on_or_before`, in the log's order.

    The same order as `body_weights`, read backwards, so it is the latest by
    date and time (LOG-5) that the calorie calculations read (R2 TDD 5.1).
    """
    row = (
        await session.execute(
            select(Entry.local_date, Measurement.value, Measurement.estimated)
            .join(
                Measurement,
                (Measurement.id == Entry.id) & (Measurement.user_id == Entry.user_id),
            )
            .where(
                Entry.user_id == user_id,
                Entry.deleted_at.is_(None),
                Measurement.deleted_at.is_(None),
                Measurement.kind == "body_weight",
                Measurement.value.is_not(None),
                Entry.local_date <= on_or_before,
            )
            .order_by(
                Entry.local_date.desc(),
                Entry.local_time.desc().nulls_first(),
                Entry.created_at.desc(),
                Entry.id.desc(),
            )
            .limit(1)
        )
    ).first()
    if row is None:
        return None
    day, value, estimated = row
    return DayValue(day, value, "value" in estimated)


async def working_sets(
    session: AsyncSession,
    user_id: UUID,
    exercises: Sequence[UUID],
    first: date,
    last: date,
) -> list[SetFact]:
    """The live sets of these exercises dated `first` to `last` (TRN-8).

    One statement: each set with its session's date, from live, finished
    sessions of live entries (a session in progress counts once finished,
    T74). Warm-ups come back marked, and the domain skips them.
    """
    if not exercises:
        return []
    rows = await session.execute(
        select(
            Entry.local_date,
            RecordedSet.exercise_id,
            RecordedSet.load_kg,
            RecordedSet.reps,
            RecordedSet.set_type,
        )
        .join(
            TrainingSession,
            (TrainingSession.id == RecordedSet.session_id)
            & (TrainingSession.user_id == RecordedSet.user_id),
        )
        .join(
            Entry,
            (Entry.id == TrainingSession.id)
            & (Entry.user_id == TrainingSession.user_id),
        )
        .where(
            RecordedSet.user_id == user_id,
            RecordedSet.deleted_at.is_(None),
            TrainingSession.deleted_at.is_(None),
            TrainingSession.finished_at.is_not(None),
            Entry.deleted_at.is_(None),
            RecordedSet.exercise_id.in_(exercises),
            Entry.local_date.between(first, last),
        )
        .order_by(Entry.local_date, RecordedSet.position)
    )
    return [
        SetFact(day, exercise_id, load, reps, warm_up=set_type == "warm_up")
        for day, exercise_id, load, reps, set_type in rows
    ]


async def runs(
    session: AsyncSession, user_id: UUID, first: date, last: date
) -> list[RunFact]:
    """Live, finished runs dated `first` to `last`, with their duration and
    distance (T71, T74).

    One statement, whatever the number of best-time goals.
    """
    rows = await session.execute(
        select(
            Entry.local_date,
            TrainingSession.duration_seconds,
            TrainingSession.distance_m,
            TrainingSession.estimated,
        )
        .join(
            Entry,
            (Entry.id == TrainingSession.id)
            & (Entry.user_id == TrainingSession.user_id),
        )
        .where(
            TrainingSession.user_id == user_id,
            TrainingSession.deleted_at.is_(None),
            TrainingSession.finished_at.is_not(None),
            Entry.deleted_at.is_(None),
            TrainingSession.activity_type == "run",
            Entry.local_date.between(first, last),
        )
        .order_by(Entry.local_date)
    )
    return [
        RunFact(day, seconds, metres, bool(estimated))
        for day, seconds, metres, estimated in rows
    ]
