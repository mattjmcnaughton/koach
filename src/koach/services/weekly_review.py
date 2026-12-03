"""The weekly review: a week's plan against what was done (T77).

Core refactor plan 3. It reads only, from the log and the plan on every read,
and stores nothing (constitution 1.6). Changes go through the usual screens or
Tell Koach. Agents read the same through `read_weekly_review` (ADR 0008).

For the Monday-to-Sunday week holding `on` (this week by default):

- **Plan vs done per day:** each plan item with its state (its outcome, or
  unrecorded once its date has passed, never skipped), each finished session
  and the plan item it fulfils, and whether the day is an off day.
- **Set misses:** for each session that fulfils a planned workout, the
  working targets it didn't meet, as Finish suggests them (T73). Unknown is
  never a miss.
- **Sessions per goal** and **goals nothing served:** the live goals of the
  current season during the week, each with the sessions that link to it.
- **Habit hits:** each habit's periods in the week, counted by the streak
  rule (domain/weekly_review.py), with hits out of the periods judged.
- **To settle:** the week's sessions whose goals are still undecided, and
  those marked No goal.

A session in progress is in none of it until Finish (T74).
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from koach.domain.dates import local_date, week_of
from koach.domain.plan_recording import Miss
from koach.domain.weekly_review import (
    PeriodHit,
    PlanState,
    hit_of,
    hit_rate,
    plan_state,
)
from koach.errors import NotFoundError
from koach.models.entries import Entry, GoalLinks
from koach.models.seasons import Goal, Habit
from koach.models.training import TrainingSession
from koach.repositories import goal_links as links
from koach.repositories.entries import EntryRepository
from koach.repositories.off_days import OffDayRepository
from koach.repositories.plans import PlanItemRepository
from koach.repositories.profiles import ProfileRepository
from koach.repositories.seasons import (
    GoalRepository,
    HabitRepository,
    SeasonRepository,
    SystemRepository,
)
from koach.repositories.training import (
    ExerciseRepository,
    RecordedSetRepository,
    RunSplitRepository,
    TrainingSessionRepository,
)
from koach.services import plan_recording, progress, seasons
from koach.services.plans import Plan, read_plans


@dataclass(frozen=True)
class ReviewSession:
    entry: Entry
    session: TrainingSession
    # The goals it served, its focus first.
    goal_ids: list[UUID]
    focus_goal_id: UUID | None
    # The plan item whose outcome names it (done, partly done or replaced).
    plan_item_id: UUID | None


@dataclass(frozen=True)
class ReviewMiss:
    miss: Miss
    exercise_name: str | None
    # The exercise's own load unit, as Finish and Week show loads.
    load_unit: str | None
    # Its number among the exercise's working sets in the plan.
    working_set: int


@dataclass(frozen=True)
class ReviewPlan:
    plan: Plan
    state: PlanState
    # The working targets a session done from it (done or partly done)
    # didn't meet; a replaced plan has none.
    misses: list[ReviewMiss]


@dataclass(frozen=True)
class ReviewDay:
    day: date
    off: bool
    plans: list[ReviewPlan]
    sessions: list[ReviewSession]


@dataclass(frozen=True)
class GoalServed:
    goal: Goal
    session_ids: list[UUID]
    focus_session_ids: list[UUID]


@dataclass(frozen=True)
class HabitHits:
    habit: Habit
    periods: list[PeriodHit]
    hits: int
    judged: int


@dataclass(frozen=True)
class WeeklyReview:
    start: date
    end: date
    today: date
    season_id: UUID | None
    days: list[ReviewDay]
    goals: list[GoalServed]
    habits: list[HabitHits]

    @property
    def unserved(self) -> list[GoalServed]:
        return [g for g in self.goals if not g.session_ids]

    def settle(self, state: GoalLinks) -> list[ReviewSession]:
        return [s for d in self.days for s in d.sessions if s.entry.goal_links == state]


async def _today(session: AsyncSession, user_id: UUID) -> date:
    profile = await ProfileRepository(session, user_id).current()
    if profile is None:
        raise NotFoundError("This account has no profile yet. Sign in again.")
    return local_date(seasons.now(), profile.time_zone)


async def read_weekly_review(
    sessions: async_sessionmaker[AsyncSession], user_id: UUID, on: date | None = None
) -> WeeklyReview:
    """The review of the week holding `on`, this week by default, read in one
    transaction."""
    async with sessions() as session:
        today = await _today(session, user_id)
        start, end = week_of(on or today)
        items = await PlanItemRepository(session, user_id).between(start, end)
        plans = await read_plans(session, user_id, items)
        entries = [
            e
            for e in await EntryRepository(session, user_id).between(start, end)
            if e.kind == "training_session"
        ]
        ids = [e.id for e in entries]
        trainings = await TrainingSessionRepository(session, user_id).for_entries(ids)
        sets = await RecordedSetRepository(session, user_id).for_sessions(ids)
        splits = await RunSplitRepository(session, user_id).for_sessions(ids)
        linked = await links.entry_links(session, user_id, ids)
        library = {
            e.id: e for e in await ExerciseRepository(session, user_id).library()
        }
        off_days = await OffDayRepository(session, user_id).dates_between(start, end)
        season = await SeasonRepository(session, user_id).current()
        goals: list[Goal] = []
        records: list[progress.HabitProgress] = []
        if season is not None:
            goals = [
                g
                for g in await GoalRepository(session, user_id).under([season.id])
                if _during(g.started_on, g.ended_on, start, end)
            ]
            systems = await SystemRepository(session, user_id).under([season.id])
            # Every habit that ran on some day of the week, also one that
            # ended or started within it.
            habits = [
                h
                for h in await HabitRepository(session, user_id).under(
                    [s.id for s in systems]
                )
                if _during(h.started_on, h.ended_on, start, end)
            ]
            records = await progress.habit_records(session, user_id, habits, end, today)

    review_plans: dict[date, list[ReviewPlan]] = defaultdict(list)
    answers: dict[UUID, UUID] = {}
    for plan in plans:
        outcome, entry = plan.outcome, plan.entry
        misses: list[ReviewMiss] = []
        if outcome is not None and entry is not None and entry.id in trainings:
            answers[entry.id] = plan.item.id
            if plan.workout is not None and outcome.outcome in ("done", "partly_done"):
                misses = _misses(plan, library, sets[entry.id], splits[entry.id])
        state = plan_state(
            None if outcome is None else outcome.outcome, plan.item.local_date, today
        )
        review_plans[plan.item.local_date].append(ReviewPlan(plan, state, misses))

    review_sessions: dict[date, list[ReviewSession]] = defaultdict(list)
    for entry in entries:
        if entry.id not in trainings:
            continue
        rows = linked.get(entry.id, [])
        review_sessions[entry.local_date].append(
            ReviewSession(
                entry,
                trainings[entry.id],
                [r.goal_id for r in rows],
                next((r.goal_id for r in rows if r.is_focus), None),
                answers.get(entry.id),
            )
        )

    week = [start + timedelta(days=i) for i in range(7)]
    days = [
        ReviewDay(d, d in off_days, review_plans[d], review_sessions[d]) for d in week
    ]
    every = [s for d in days for s in d.sessions]
    served = [
        GoalServed(
            g,
            [s.entry.id for s in every if g.id in s.goal_ids],
            [s.entry.id for s in every if s.focus_goal_id == g.id],
        )
        for g in goals
    ]
    habit_hits = []
    for found in records:
        periods = [
            PeriodHit(
                p.first, p.last, hit_of(p, today, off_days, found.habit.started_on)
            )
            for p in found.record
            if start <= p.first and p.last <= end
        ]
        habit_hits.append(HabitHits(found.habit, periods, *hit_rate(periods)))
    return WeeklyReview(
        start,
        end,
        today,
        None if season is None else season.id,
        days,
        served,
        habit_hits,
    )


def _during(started: date, ended: date | None, start: date, end: date) -> bool:
    """Live on some day from `start` to `end` (it ends on `ended`, exclusive)."""
    return started <= end and (ended is None or ended > start)


def _misses(plan: Plan, library: dict, rows, splits) -> list[ReviewMiss]:
    planned = plan_recording.planned_sets(plan, library)
    _, suggestion = plan_recording.account(planned, rows, splits)
    found = []
    for m in suggestion.misses:
        working = sum(
            1
            for p in planned
            if p.exercise_id == m.exercise_id
            and p.number <= m.number
            and p.target.set_type != "warm_up"
        )
        exercise = library.get(m.exercise_id)
        found.append(
            ReviewMiss(
                m,
                None if exercise is None else exercise.name,
                None if exercise is None else exercise.unit,
                working,
            )
        )
    return found
