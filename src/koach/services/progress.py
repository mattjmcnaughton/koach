"""Habit progress and the recent record for the current season (T17, TDD 7.1).

Read only, computed from the log on every read and never stored
(constitution 1.6). Today, Week and Season show the current season's habits,
so progress is read for those that show in the periods holding `on`
(SEA-1, D2). The rules are pure, in `domain.habit_progress` and
`domain.recent_record`; this module only gathers what they read.

The read takes a fixed number of queries however many habits the season has:
the season tree, every target of its habits, the check-ins of every period in
the record, and the log over the record's whole span, each one statement.
"""

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from koach.domain.dates import local_date
from koach.domain.habit_progress import HabitRule, Reading
from koach.domain.recent_record import RecordedPeriod, periods, recent_record
from koach.domain.seasons import Target, in_force
from koach.errors import NotFoundError
from koach.models.seasons import Habit, HabitTarget
from koach.repositories.profiles import ProfileRepository
from koach.repositories.progress import log_between
from koach.repositories.seasons import (
    CheckInRepository,
    HabitTargetRepository,
    SeasonRepository,
)
from koach.services import seasons


@dataclass(frozen=True)
class HabitProgress:
    habit: Habit
    period_start: date
    period_end: date
    # In force on the period's last day (D2); None without one.
    target: HabitTarget | None
    reading: Reading
    # Oldest first, ending with this period (SEA-11).
    record: Sequence[RecordedPeriod]


@dataclass(frozen=True)
class ProgressView:
    # None when no season is current.
    season_id: UUID | None
    on: date
    habits: list[HabitProgress]


def rule_of(habit: Habit) -> HabitRule:
    return HabitRule(
        period=habit.period,
        measure=habit.measure,
        matcher=habit.matcher,
        activity_type=habit.activity_type,
        nutrient=habit.nutrient,
        food_label=habit.food_label,
        measurement_kind=habit.measurement_kind,
    )


def _target(row: HabitTarget | None) -> Target | None:
    return None if row is None else Target(row.value, row.direction, row.tolerance)


async def _today(session: AsyncSession, user_id: UUID) -> date:
    profile = await ProfileRepository(session, user_id).current()
    if profile is None:
        raise NotFoundError("This account has no profile yet. Sign in again.")
    return local_date(seasons.now(), profile.time_zone)


async def read_progress(
    sessions: async_sessionmaker[AsyncSession], user_id: UUID, on: date | None = None
) -> ProgressView:
    """Each shown habit's progress for the period holding `on` (today by default)."""
    async with sessions() as session:
        today = await _today(session, user_id)
        day = on or today
        season = await SeasonRepository(session, user_id).current()
        if season is None:
            return ProgressView(None, day, [])
        tree = await seasons.season_tree(session, season, day)
        habits = [h.habit for h in tree.habits()]
        found = await habit_records(session, user_id, habits, day, today)
    return ProgressView(season.id, day, found)


async def habit_records(
    session: AsyncSession,
    user_id: UUID,
    habits: Sequence[Habit],
    day: date,
    today: date,
) -> list[HabitProgress]:
    """Each habit's progress and recent record ending with the period holding
    `day`, in four queries whatever the number of habits. A period the habit
    doesn't run in has no mark; the weekly review (T77) passes habits that
    ended or started within the week, so the period holding `day` may be one."""
    if not habits:
        return []
    spans = {h.id: periods(rule_of(h), day) for h in habits}
    targets: dict[UUID, list[HabitTarget]] = defaultdict(list)
    for row in await HabitTargetRepository(session, user_id).for_habits(
        [h.id for h in habits]
    ):
        targets[row.habit_id].append(row)
    answers = await CheckInRepository(session, user_id).for_periods(
        [
            (h.id, first)
            for h in habits
            if h.measure == "check_in"
            for first, _ in spans[h.id]
        ]
    )
    first = min(span[0][0] for span in spans.values())
    last = max(span[-1][1] for span in spans.values())
    log = await log_between(session, user_id, first, last)

    found: list[HabitProgress] = []
    for habit in habits:
        rule = rule_of(habit)
        rows = targets[habit.id]
        record = recent_record(
            rule,
            day,
            started_on=habit.started_on,
            ended_on=habit.ended_on,
            target_on=lambda end, rows=rows: _target(in_force(rows, end)),
            answer_for=lambda start, habit=habit: (
                None if (row := answers.get((habit.id, start))) is None else row.answer
            ),
            log=log,
            today=today,
        )
        current = record[-1]
        found.append(
            HabitProgress(
                habit,
                current.first,
                current.last,
                in_force(rows, current.last),
                current.reading or Reading("not_recorded"),
                record,
            )
        )
    return found
