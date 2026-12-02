"""Chart series DTOs (T87, plan 4.6).

Read only. Values travel as decimal strings in metric (D9), in `unit`: kg,
seconds per km (`s_per_km`, a best time charts as its pace), `count`, a
nutrient's kcal, g or mg, `steps`, `h`, `portions`, or a goal's own unit.
A day or week with no reading has no point, never a 0 (constitution 1.1).
"""

from datetime import date
from decimal import Decimal
from typing import TYPE_CHECKING, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from koach.domain.food import Nutrient
from koach.domain.seasons import ActivityType, GoalDirection, GoalKind, Period
from koach.domain.series import SeriesKind, SeriesQuery

if TYPE_CHECKING:
    from koach.services.series import Series


class SeriesQueryIn(BaseModel):
    """What to chart: a kind, what it reads, and the days."""

    model_config = ConfigDict(extra="forbid")

    kind: SeriesKind = Field(
        description=(
            "goal: a goal's reading (goal_id). exercise_best: an exercise's "
            "heaviest working set a day; exercise_e1rm: its best estimated "
            "one-rep max a day (exercise_id). run_pace: the best pace a day over "
            "runs of at least distance_m. body_weight: the day's latest weigh-in. "
            "nutrient: a nutrient's total a day. habit: a habit's hits a week and "
            "its streak (habit_id). sessions: finished sessions a week, of one "
            "activity_type or all."
        )
    )
    goal_id: UUID | None = None
    exercise_id: UUID | None = None
    habit_id: UUID | None = None
    nutrient: Nutrient | None = None
    activity_type: ActivityType | None = None
    distance_m: Decimal | None = Field(default=None, gt=0)
    start: date | None = Field(
        default=None,
        description="The first day; the goal's or habit's start, or the season's.",
    )
    end: date | None = Field(default=None, description="The last day; today.")

    def query(self) -> SeriesQuery:
        return SeriesQuery(**self.model_dump())


class PointOut(BaseModel):
    # The day, or the week's Monday for a weekly series.
    on: date
    value: Decimal
    estimated: bool
    # A known sum with a gap: shown with a trailing plus.
    incomplete: bool
    # A bar's own target: a week habit's, or the days judged that week for
    # a day habit ("2 of 6").
    target: Decimal | None
    # Whether a bar reached its target by the habit's own rule, so an "at
    # most" limit reads the right way; null for a line's point.
    reached: bool | None


class SeriesOut(BaseModel):
    kind: SeriesKind
    # The span read; `start` is the day it counts from.
    start: date
    end: date
    today: date
    period: Literal["day", "week"]
    unit: str | None
    title: str | None
    points: list[PointOut]
    goal_id: UUID | None
    goal_kind: GoalKind | None
    # A goal's threshold in `unit`: a best time's as its pace.
    threshold: Decimal | None
    threshold_high: Decimal | None
    direction: GoalDirection | None
    habit_id: UUID | None
    habit_period: Period | None
    # Consecutive reached periods of a habit, skipping off days; null when it
    # has nothing to reach.
    streak: int | None


class GoalSeriesOut(BaseModel):
    """Every current-season goal's series; empty with no current season."""

    series: list[SeriesOut]


def series_out(series: "Series") -> SeriesOut:
    goal, habit = series.goal, series.habit
    return SeriesOut(
        kind=series.kind,
        start=series.start,
        end=series.end,
        today=series.today,
        period=series.period,
        unit=series.unit,
        title=series.title or (goal.title if goal else habit.title if habit else None),
        points=[
            PointOut(
                on=p.on,
                value=p.value,
                estimated=p.estimated,
                incomplete=p.incomplete,
                target=p.target,
                reached=p.reached,
            )
            for p in series.points
        ],
        goal_id=None if goal is None else goal.id,
        goal_kind=None if goal is None else goal.kind,
        threshold=series.threshold,
        threshold_high=series.threshold_high,
        direction=series.direction,
        habit_id=None if habit is None else habit.id,
        habit_period=None if habit is None else habit.period,
        streak=series.streak,
    )
