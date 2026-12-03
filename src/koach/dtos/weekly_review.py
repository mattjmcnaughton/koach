"""The weekly review's DTOs (T77).

Read only. Values travel in metric, as decimal strings (D9): a miss's
`planned` and `actual` are reps, kg, metres, seconds, or seconds per km for a
pace, and both are null when the set wasn't done. A plan item's `state` is its
outcome, or `unrecorded` once its date has passed (never skipped) and
`planned` until then. A habit period's `hit` follows the streak rule: `off`
periods, the one `in_progress` and `upcoming` ones are judged by nothing, and
`not_recorded` is a miss but never shown as a failure.
"""

from datetime import date
from decimal import Decimal
from typing import TYPE_CHECKING
from uuid import UUID

from pydantic import BaseModel

from koach.domain.plan_recording import MissKind
from koach.domain.plans import PlanKind
from koach.domain.training import ActivityType, LoadUnit
from koach.domain.weekly_review import Hit, PlanState
from koach.models.entries import GoalLinks

if TYPE_CHECKING:
    from koach.services.weekly_review import (
        HabitHits,
        ReviewMiss,
        ReviewPlan,
        ReviewSession,
        WeeklyReview,
    )


class ReviewMissOut(BaseModel):
    exercise_id: UUID
    exercise_name: str | None
    # The exercise's load unit (kg or lb), as other training screens show loads.
    load_unit: LoadUnit | None
    # Its number among the plan's targets of that exercise, from 1, and
    # among its working sets, as the screens number them.
    set: int
    working_set: int
    kind: MissKind
    planned: Decimal | None
    actual: Decimal | None
    # A steady run's slow split, from 1, when its splits judged its pace.
    split: int | None = None


class ReviewPlanOut(BaseModel):
    plan_item_id: UUID
    kind: PlanKind
    # Null for planned rest.
    name: str | None
    activity_type: ActivityType | None
    state: PlanState
    # The session that fulfils it, when one does.
    entry_id: UUID | None
    focus_goal_id: UUID | None
    goal_ids: list[UUID]
    misses: list[ReviewMissOut]


class ReviewSessionOut(BaseModel):
    entry_id: UUID
    local_date: date
    activity_type: ActivityType
    duration_seconds: int | None
    distance_m: Decimal | None
    # undecided, linked, or none (the person's No goal).
    goal_links: GoalLinks
    focus_goal_id: UUID | None
    goal_ids: list[UUID]
    # The plan item whose outcome names it (done, partly done or replaced);
    # null for an unplanned session.
    plan_item_id: UUID | None


class ReviewDayOut(BaseModel):
    day: date
    off: bool
    plans: list[ReviewPlanOut]
    sessions: list[ReviewSessionOut]


class ReviewGoalOut(BaseModel):
    goal_id: UUID
    title: str
    # Set once the goal has ended: a session can no longer be linked to it.
    ended_on: date | None
    session_ids: list[UUID]
    # The sessions with this goal as their focus.
    focus_session_ids: list[UUID]


class ReviewPeriodOut(BaseModel):
    period_start: date
    period_end: date
    # Null for a period the habit doesn't run in.
    hit: Hit | None


class ReviewHabitOut(BaseModel):
    habit_id: UUID
    title: str
    period: str
    periods: list[ReviewPeriodOut]
    # Reached periods out of those judged (off, in progress and upcoming left out).
    hits: int
    judged: int


class WeeklyReviewOut(BaseModel):
    """The week from `start` (Monday) to `end` (Sunday), as of `today`.

    `season_id` is null, with no goals or habits, when no season is current.
    `unserved_goal_ids` are the goals no session of the week served;
    `undecided` and `no_goal` list the sessions whose goals are still to
    settle, and those marked No goal.
    """

    start: date
    end: date
    today: date
    season_id: UUID | None
    days: list[ReviewDayOut]
    goals: list[ReviewGoalOut]
    unserved_goal_ids: list[UUID]
    habits: list[ReviewHabitOut]
    undecided: list[UUID]
    no_goal: list[UUID]


def _miss_out(found: "ReviewMiss") -> ReviewMissOut:
    m = found.miss
    return ReviewMissOut(
        exercise_id=m.exercise_id,
        exercise_name=found.exercise_name,
        load_unit=found.load_unit,  # ty: ignore[invalid-argument-type]
        set=m.number,
        working_set=found.working_set,
        kind=m.kind,
        planned=m.planned,
        actual=m.actual,
        split=m.split,
    )


def _plan_out(p: "ReviewPlan") -> ReviewPlanOut:
    workout = p.plan.workout
    return ReviewPlanOut(
        plan_item_id=p.plan.item.id,
        kind=p.plan.item.kind,
        name=None if workout is None else workout.name,
        activity_type=None if workout is None else workout.activity_type,
        state=p.state,
        entry_id=None if p.plan.entry is None else p.plan.entry.id,
        focus_goal_id=p.plan.goals.focus_goal_id,
        goal_ids=list(p.plan.goals.goal_ids),
        misses=[_miss_out(m) for m in p.misses],
    )


def _session_out(s: "ReviewSession") -> ReviewSessionOut:
    return ReviewSessionOut(
        entry_id=s.entry.id,
        local_date=s.entry.local_date,
        activity_type=s.session.activity_type,
        duration_seconds=s.session.duration_seconds,
        distance_m=s.session.distance_m,
        goal_links=s.entry.goal_links,
        focus_goal_id=s.focus_goal_id,
        goal_ids=s.goal_ids,
        plan_item_id=s.plan_item_id,
    )


def _habit_out(h: "HabitHits") -> ReviewHabitOut:
    return ReviewHabitOut(
        habit_id=h.habit.id,
        title=h.habit.title,
        period=h.habit.period,
        periods=[
            ReviewPeriodOut(period_start=p.first, period_end=p.last, hit=p.hit)
            for p in h.periods
        ],
        hits=h.hits,
        judged=h.judged,
    )


def weekly_review_out(review: "WeeklyReview") -> WeeklyReviewOut:
    return WeeklyReviewOut(
        start=review.start,
        end=review.end,
        today=review.today,
        season_id=review.season_id,
        days=[
            ReviewDayOut(
                day=d.day,
                off=d.off,
                plans=[_plan_out(p) for p in d.plans],
                sessions=[_session_out(s) for s in d.sessions],
            )
            for d in review.days
        ],
        goals=[
            ReviewGoalOut(
                goal_id=g.goal.id,
                title=g.goal.title,
                ended_on=g.goal.ended_on,
                session_ids=g.session_ids,
                focus_session_ids=g.focus_session_ids,
            )
            for g in review.goals
        ],
        unserved_goal_ids=[g.goal.id for g in review.unserved],
        habits=[_habit_out(h) for h in review.habits],
        undecided=[s.entry.id for s in review.settle("undecided")],
        no_goal=[s.entry.id for s in review.settle("none")],
    )
