"""Habit progress and the recent record for the current season (T17, TDD 7.1).

Read only, computed from the log on every read and never stored
(constitution 1.6). Today, Week and Season show the current season's habits,
so progress is read for those that show in the periods holding `on`
(SEA-1, D2). The rules are pure, in `domain.habit_progress` and
`domain.recent_record`; this module only gathers what they read.

The read takes a fixed number of queries however many habits the season has:
the season tree, every target of its habits, the check-ins of every period in
the record, and the log over the record's whole span, each one statement.
Each habit's streak (T87) is its own read of the same kind, over a longer but
bounded span (`habit_histories`).
"""

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from koach.domain.dates import local_date
from koach.domain.habit_progress import HabitRule, Reading
from koach.domain.recent_record import (
    PERIODS,
    RecordedPeriod,
    periods,
    recent_record,
)
from koach.domain.seasons import Target, in_force, period_of
from koach.domain.series import streak
from koach.domain.weekly_review import PeriodHit, hit_of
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
    # Consecutive reached periods through this one (T87); None when the habit
    # has nothing to reach. Only `read_progress` reads it.
    streak: int | None = None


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
        # One read of each habit's bounded history gives both its recent
        # record (the tail) and its streak (T87).
        histories = await habit_histories(session, user_id, habits, day, today)
    return ProgressView(season.id, day, [h.progress for h in histories.values()])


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


# The longest history a streak reads: a year of days, two years of weeks. A
# longer streak reads as this many; the bound keeps every read a few small
# queries whatever `on` or the habit's start.
STREAK_PERIODS = {"day": 366, "week": 104}


@dataclass(frozen=True)
class HabitHistory:
    """A habit's periods up to the one holding `day`, each with how it counts
    toward a streak (T87)."""

    habit: Habit
    record: Sequence[RecordedPeriod]
    target_rows: Sequence[HabitTarget]
    hits: list[PeriodHit]

    @property
    def targets(self) -> list[Target | None]:
        """Each period's target, in force on its last day (D2)."""
        return [_target(in_force(self.target_rows, p.last)) for p in self.record]

    @property
    def progress(self) -> HabitProgress:
        """The period holding `day`, its recent record and the streak."""
        current = self.record[-1]
        return HabitProgress(
            self.habit,
            current.first,
            current.last,
            in_force(self.target_rows, current.last),
            current.reading or Reading("not_recorded"),
            self.record[-PERIODS[self.habit.period] :],
            self.streak,
        )

    @property
    def streak(self) -> int | None:
        """None when the habit has nothing to reach: no target, not a check-in."""
        reachable = self.habit.measure == "check_in" or any(
            t is not None and t.value is not None for t in self.targets
        )
        return streak([p.hit for p in self.hits]) if reachable else None


async def habit_histories(
    session: AsyncSession,
    user_id: UUID,
    habits: Sequence[Habit],
    day: date,
    today: date,
) -> dict[UUID, HabitHistory]:
    """Each habit's history from its start, at most `STREAK_PERIODS` back, to
    the period holding `day`; four queries whatever the number of habits.
    Periods before the habit started have no mark, as in the recent record,
    so the history is never shorter than it."""
    if not habits:
        return {}
    end = day
    spans: dict[UUID, list[tuple[date, date]]] = {}
    for habit in habits:
        rule = rule_of(habit)
        step = 1 if rule.period == "day" else 7
        since = (end - period_of(rule.period, habit.started_on)[0]).days // step + 1
        count = min(max(since, PERIODS[rule.period]), STREAK_PERIODS[rule.period])
        spans[habit.id] = periods(rule, end, count)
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
    log = await log_between(
        session,
        user_id,
        min(span[0][0] for span in spans.values()),
        max(span[-1][1] for span in spans.values()),
    )

    found: dict[UUID, HabitHistory] = {}
    for habit in habits:
        rows = targets[habit.id]
        record = recent_record(
            rule_of(habit),
            end,
            started_on=habit.started_on,
            ended_on=habit.ended_on,
            target_on=lambda last, rows=rows: _target(in_force(rows, last)),
            answer_for=lambda start, habit=habit: (
                None if (row := answers.get((habit.id, start))) is None else row.answer
            ),
            log=log,
            today=today,
            count=len(spans[habit.id]),
        )
        found[habit.id] = HabitHistory(
            habit,
            record,
            rows,
            [
                PeriodHit(
                    p.first, p.last, hit_of(p, today, log.off_days, habit.started_on)
                )
                for p in record
            ],
        )
    return found
