"""Goal value and goal status DTOs (T18, TDD 5.2, 7.2, D9, UI-4).

A goal value is a number in the goal's own unit, never converted; it travels
as a decimal string. No write DTO has a source field (constitution 1.4), and
`extra="forbid"` refuses one sent anyway.

Status is read only. A value is kg for body weight and loads, and the goal's
unit for goal values. `value` is the value that decided the status: the
reaching day's, the best so far, a keep goal's latest, or for `not_known` the
last value; `null` when there is none ("no values"), never 0 (constitution
1.1). `state` carries the colour: grey for `not_known` and for no value, ink
for `not_yet` and `not_reached_by`, pine for `reached`, `holding` and `kept`,
honey for `slipped` and `not_kept`.

The season list (`GET /api/seasons`, SEA-10) lives here, not in dtos/seasons,
because each season carries its goals' status and dtos/seasons cannot import
this module back.

Each write's fields are one `*Fields` model, shared by the API body, which adds
the client-chosen `id`, and by its catalog tool, which derives the ID from the
Turn (services/tools/goals.py), so the two cannot drift (ADR 0008).
"""

from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from koach.domain.goal_status import (
    DayValue,
    GoalState,
    GoalStatus,
    WeekState,
    pace_s_per_km,
)
from koach.dtos.seasons import GoalOut, Number, SeasonOut, season_out
from koach.models.seasons import Goal, Source

if TYPE_CHECKING:
    from collections.abc import Sequence

    from koach.services.goals import GoalStatusView, SeasonGoals


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class GoalValueFields(_In):
    goal_id: UUID
    on_date: date
    # In the goal's own unit, such as minutes for a 5 km time.
    value: Number


class GoalValueIn(GoalValueFields):
    id: UUID


class GoalValueEdit(_In):
    """The fields to set; a field left out keeps its value."""

    on_date: date | None = None
    value: Number | None = None


class GoalValueOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    goal_id: UUID
    on_date: date
    value: Number
    # Who recorded it; an edit keeps it (ADR 0008).
    source: Source
    agent_id: str | None
    updated_at: datetime


class GoalValuesOut(BaseModel):
    """A goal's live values, newest first."""

    values: list[GoalValueOut]


class DayValueOut(BaseModel):
    on_date: date
    # As stored, so a load entered in lb keeps every kg decimal; seconds for a
    # best time.
    value: Decimal
    estimated: bool
    # Best time only: the pace over the goal's distance, seconds per km.
    pace_s_per_km: Decimal | None = None


class WeekOut(BaseModel):
    """A week of a keep goal's window, Monday to Sunday clipped to the window."""

    first: date
    last: date
    state: WeekState
    # The latest value in the week, which decided it.
    value: DayValueOut | None


class GoalStatusOut(BaseModel):
    goal_id: UUID
    state: GoalState
    # Today, or the day before the goal was removed.
    as_of: date
    value: DayValueOut | None
    # The value that decided the status is an estimate.
    estimated: bool
    # Keep goals: the window's last 8 weeks so far, oldest first.
    weeks: list[WeekOut]
    # Keep goals: of all the window's weeks so far, how many have a value.
    weeks_recorded: int | None
    weeks_total: int | None
    # Achievements: the best up to `as_of`, from before the goal counted
    # too, shown beside it; it never decides the state (T71).
    all_time_best: DayValueOut | None


class GoalStatusesOut(BaseModel):
    """Each current-season goal's status; `season_id` is null without one."""

    season_id: UUID | None
    today: date
    goals: list[GoalStatusOut]


def _day(value: DayValue | None, goal: Goal | None = None) -> DayValueOut | None:
    if value is None:
        return None
    pace = None
    if goal is not None and goal.reads == "best_time":
        assert goal.distance_m is not None
        pace = pace_s_per_km(value.value, goal.distance_m)
    return DayValueOut(
        on_date=value.day,
        value=value.value,
        estimated=value.estimated,
        pace_s_per_km=pace,
    )


def status_out(goal: Goal, status: GoalStatus) -> GoalStatusOut:
    return GoalStatusOut(
        goal_id=goal.id,
        state=status.state,
        as_of=status.as_of,
        value=_day(status.value, goal),
        estimated=status.estimated,
        weeks=[
            WeekOut(first=w.first, last=w.last, state=w.state, value=_day(w.value))
            for w in status.weeks
        ],
        weeks_recorded=status.weeks_recorded,
        weeks_total=status.weeks_total,
        all_time_best=_day(status.all_time_best, goal),
    )


def statuses_out(view: "GoalStatusView") -> GoalStatusesOut:
    return GoalStatusesOut(
        season_id=view.season_id,
        today=view.today,
        goals=[status_out(goal, status) for goal, status in view.goals],
    )


class SeasonGoalOut(BaseModel):
    goal: GoalOut
    status: GoalStatusOut


class ListedSeasonOut(SeasonOut):
    # The day its goals' status reads as of: its end date once that has
    # passed, otherwise today (SEA-10, TDD R2 Q14).
    as_of: date
    # Goals removed on or before `as_of` are left out.
    goals: list[SeasonGoalOut]


class SeasonsOut(BaseModel):
    """Every season, newest first, with its goals and their status."""

    seasons: list[ListedSeasonOut]


def seasons_out(found: "Sequence[SeasonGoals]") -> SeasonsOut:
    return SeasonsOut(
        seasons=[
            ListedSeasonOut(
                **season_out(s.season).model_dump(),
                as_of=s.as_of,
                goals=[
                    SeasonGoalOut(
                        goal=GoalOut.model_validate(goal),
                        status=status_out(goal, status),
                    )
                    for goal, status in s.goals
                ],
            )
            for s in found
        ]
    )
