"""Chart series from the log, for the app and the agent (T87, plan 4.6).

Read only, computed on every read and never stored (constitution 1.6). The
rules are pure, in `domain.series` and `domain.goal_status`; this module only
gathers what they read. Agents read the same through `read_series` (ADR 0008),
and T86's `show_chart` runs this read, so a chart is always a log query.

Values are metric as stored (D9): kg, seconds per km, a nutrient's own unit or
a goal's; the browser shows them in the person's units. Every series reads
only finished sessions (T74), and a goal's counts only from its start date,
the day it was created (T71). A habit's series carries its streak.
"""

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Literal, assert_never
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from koach.domain.goal_status import (
    DayValue,
    latest_per_day,
    pace_s_per_km,
    personal_records,
)
from koach.domain.seasons import GoalDirection
from koach.domain.series import (
    Point,
    SeriesKind,
    SeriesQuery,
    day_habit_weeks,
    e1rm_per_day,
    nutrient_per_day,
    pace_per_day,
    points,
    sessions_per_week,
    week_habit_points,
)
from koach.domain.weekly_review import PeriodHit
from koach.errors import AppError, ErrorDetail, NotFoundError
from koach.models.seasons import Goal, Habit
from koach.repositories.goal_values import (
    GoalValueRepository,
    body_weights,
    runs,
    working_sets,
)
from koach.repositories.progress import log_between, session_dates
from koach.repositories.seasons import (
    GoalRepository,
    HabitRepository,
    SeasonRepository,
)
from koach.repositories.training import ExerciseRepository
from koach.services.profile import require_person_in_browser
from koach.services.progress import _today, habit_histories
from koach.services.unit_of_work import Actor

# Without a season, a series that isn't a goal's or a habit's reads this far back.
DEFAULT_DAYS = 84
# The longest span one read covers, so a read stays a few small queries.
MAX_DAYS = 731

_NUTRIENT_UNITS: dict[str, str] = {
    "calories": "kcal",
    "protein": "g",
    "carbs": "g",
    "fat": "g",
    "fibre_g": "g",
    "sugar_g": "g",
    "saturated_fat_g": "g",
    "sodium_mg": "mg",
}

# A series' title where no goal, habit or exercise names it (T86's chart
# cards and the app's charts alike).
_NUTRIENT_TITLES: dict[str, str] = {
    "calories": "Calories a day",
    "protein": "Protein a day",
    "carbs": "Carbs a day",
    "fat": "Fat a day",
    "fibre_g": "Fibre a day",
    "sugar_g": "Sugar a day",
    "saturated_fat_g": "Saturated fat a day",
    "sodium_mg": "Sodium a day",
}


def _pace_title(metres: Decimal) -> str:
    km = metres / 1000
    return f"Run pace over {km.normalize():f} km"


class SeriesQueryError(AppError):
    status_code = 422
    code = "validation_failed"

    def __init__(self, field: str, problem: str) -> None:
        super().__init__(
            f"This chart needs {problem}.", [ErrorDetail(field=field, problem=problem)]
        )


@dataclass(frozen=True)
class Series:
    kind: SeriesKind
    # The span read: `start` is the day it counts from.
    start: date
    end: date
    today: date
    # A point per day, or per week (by its Monday) for bars.
    period: Literal["day", "week"]
    # kg, s_per_km, count, a nutrient's unit (kcal, g, mg), steps, h,
    # portions, or a goal's own unit; None for a goal value with none.
    unit: str | None
    points: list[Point]
    goal: Goal | None = None
    # A goal's threshold in the series' unit: a best time's as a pace.
    threshold: Decimal | None = None
    threshold_high: Decimal | None = None
    direction: GoalDirection | None = None
    habit: Habit | None = None
    # The exercise's name, for an exercise's series.
    title: str | None = None
    # A habit's streak in its periods, or None when it has nothing to reach
    # (no target and not a check-in).
    streak: int | None = None


def _need[T](value: T | None, field: str, problem: str) -> T:
    if value is None:
        raise SeriesQueryError(field, problem)
    return value


def _span(
    query: SeriesQuery, default: date, end: date, earliest: date | None = None
) -> tuple[date, date]:
    """The days to read: the query's, or `default` to `end`, never before
    `earliest` (a goal's or habit's start). An explicit span over `MAX_DAYS`
    is refused; a default one is shortened to the last `MAX_DAYS`."""
    last = min(end, query.end or end)
    if query.start is not None:
        first = query.start
        if (last - first).days > MAX_DAYS:
            raise SeriesQueryError("start", f"a span of {MAX_DAYS} days or fewer")
    else:
        first = max(default, last - timedelta(days=MAX_DAYS))
    if earliest is not None:
        first = max(first, earliest)
    return first, last


async def read_series(
    sessions: async_sessionmaker[AsyncSession], user_id: UUID, query: SeriesQuery
) -> Series:
    """One series, read in one transaction (see the module)."""
    async with sessions() as session:
        today = await _today(session, user_id)
        if query.kind == "goal":
            return await _goal_series(session, user_id, query, today)
        if query.kind == "habit":
            return await _habit_series(session, user_id, query, today)
        season = await SeasonRepository(session, user_id).current()
        start = (
            season.starts_on
            if season is not None and season.starts_on <= today
            else today - timedelta(days=DEFAULT_DAYS)
        )
        first, last = _span(query, start, today)
        return await _log_series(session, user_id, query, today, first, last)


async def read_goal_series(
    sessions: async_sessionmaker[AsyncSession], actor: Actor
) -> list[Series]:
    """Every current-season goal's series, as `read_series` reads each, in one
    request: Season draws a chart on every goal card and keeps a fixed set of
    reads however many goals it shows (T75). A few queries per goal.

    For the person in the browser only (PERSON_ONLY): agents read each goal
    through `read_series` (ADR 0008)."""
    require_person_in_browser(actor)
    user_id = actor.user_id
    async with sessions() as session:
        today = await _today(session, user_id)
        season = await SeasonRepository(session, user_id).current()
        if season is None:
            return []
        goals = await GoalRepository(session, user_id).under([season.id])
        return [
            await _goal_series(
                session, user_id, SeriesQuery("goal", goal_id=g.id), today, g
            )
            for g in goals
        ]


async def _log_series(
    session: AsyncSession,
    user_id: UUID,
    query: SeriesQuery,
    today: date,
    first: date,
    last: date,
) -> Series:
    def series(unit: str, found: list[Point], title: str | None = None) -> Series:
        return Series(query.kind, first, last, today, "day", unit, found, title=title)

    match query.kind:
        case "exercise_best" | "exercise_e1rm":
            exercise_id = _need(query.exercise_id, "exercise_id", "an exercise")
            exercise = await ExerciseRepository(session, user_id).get(exercise_id)
            if exercise is None:
                raise NotFoundError("That exercise isn't in your library.")
            sets = await working_sets(session, user_id, [exercise_id], first, last)
            if query.kind == "exercise_best":
                values = personal_records(sets, exercise_id, 1)
            elif exercise.load_convention == "bodyweight_plus":
                values = []  # no one-rep max on an added load (TRN-6)
            else:
                values = e1rm_per_day(sets, exercise_id)
            return series("kg", points(values, first, last), exercise.name)
        case "run_pace":
            metres = _need(query.distance_m, "distance_m", "a distance in metres")
            found = pace_per_day(await runs(session, user_id, first, last), metres)
            return series("s_per_km", points(found, first, last), _pace_title(metres))
        case "body_weight":
            found = latest_per_day(await body_weights(session, user_id, first, last))
            return series("kg", points(found, first, last), "Body weight")
        case "nutrient":
            nutrient = _need(query.nutrient, "nutrient", "a nutrient")
            log = await log_between(session, user_id, first, last)
            return series(
                _NUTRIENT_UNITS[nutrient],
                nutrient_per_day(nutrient, log, first, last, today),
                _NUTRIENT_TITLES[nutrient],
            )
        case "sessions":
            days = await session_dates(
                session, user_id, first, last, query.activity_type
            )
            found = sessions_per_week(days, first, last)
            what = (query.activity_type or "").replace("_", " ").capitalize()
            title = f"{what} sessions a week" if what else "Sessions a week"
            return Series(
                query.kind, first, last, today, "week", "count", found, title=title
            )
        case "goal" | "habit":
            raise AssertionError("read by their own series")
        case _:
            assert_never(query.kind)


async def _goal_series(
    session: AsyncSession,
    user_id: UUID,
    query: SeriesQuery,
    today: date,
    goal: Goal | None = None,
) -> Series:
    if goal is None:
        goal_id = _need(query.goal_id, "goal_id", "a goal")
        goal = await GoalRepository(session, user_id).get(goal_id)
        if goal is None:
            raise NotFoundError("That goal doesn't exist.")
    as_of = today if goal.ended_on is None else min(today, goal.ended_on - timedelta(1))
    first, last = _span(query, goal.started_on, as_of, goal.started_on)
    threshold = goal.threshold
    found: list[DayValue] = []
    match goal.reads:
        case "goal_values":
            unit = goal.unit
            values = await GoalValueRepository(session, user_id).for_goals([goal.id])
            found = values.get(goal.id, [])
        case "body_weight":
            unit = "kg"
            found = latest_per_day(await body_weights(session, user_id, first, last))
        case "personal_record":
            assert goal.exercise_id is not None and goal.reps is not None
            unit = "kg"
            sets = await working_sets(session, user_id, [goal.exercise_id], first, last)
            found = personal_records(sets, goal.exercise_id, goal.reps)
        case "best_time":
            # A best time charts as its pace, so its threshold does too.
            assert goal.distance_m is not None
            unit = "s_per_km"
            threshold = pace_s_per_km(goal.threshold, goal.distance_m)
            found = pace_per_day(
                await runs(session, user_id, first, last), goal.distance_m
            )
        case _:
            assert_never(goal.reads)
    return Series(
        "goal",
        first,
        last,
        today,
        "day",
        unit,
        points(found, first, last),
        goal=goal,
        title=goal.title,
        threshold=threshold,
        threshold_high=goal.threshold_high,
        direction=goal.direction,
    )


async def _habit_series(
    session: AsyncSession, user_id: UUID, query: SeriesQuery, today: date
) -> Series:
    habit_id = _need(query.habit_id, "habit_id", "a habit")
    habit = await HabitRepository(session, user_id).get(habit_id)
    if habit is None:
        raise NotFoundError("That habit doesn't exist.")
    end = today
    if habit.ended_on is not None:
        end = min(today, habit.ended_on - timedelta(days=1))
    history = (await habit_histories(session, user_id, [habit], end, today))[habit.id]
    # The history reads a bounded span back (STREAK_PERIODS), so the bars do too.
    first, last = _span(query, habit.started_on, end, history.record[0].first)
    in_span = [
        (p, t, h.hit)
        for p, t, h in zip(history.record, history.targets, history.hits, strict=True)
        if p.last >= first and p.first <= last
    ]
    if habit.period == "day":
        found = day_habit_weeks([PeriodHit(p.first, p.last, h) for p, _, h in in_span])
    else:
        found = week_habit_points(in_span)
    return Series(
        "habit",
        first,
        last,
        today,
        "week",
        _habit_unit(habit),
        found,
        title=habit.title,
        habit=habit,
        streak=history.streak,
    )


def _habit_unit(habit: Habit) -> str:
    """What a habit's weekly bars count: days, or the week's own measure."""
    if habit.period == "day" or habit.measure != "amount":
        return "count"
    if habit.matcher == "nutrient" and habit.nutrient is not None:
        return _NUTRIENT_UNITS[habit.nutrient]
    if habit.matcher == "food_label":
        return "portions"
    return "h" if habit.measurement_kind == "sleep" else "steps"
