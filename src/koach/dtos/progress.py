"""Habit progress and recent record DTOs (T17, TDD 7.1, SEA-11, UI-4).

Read only. Values travel as decimal strings in metric (D9): a count, steps,
hours of sleep, kcal, grams or portions. `value` is `null` when nothing is
known, never 0 (constitution 1.1); `incomplete` with `gaps` is the known sum
with a gap, shown with a trailing plus. `state` carries the colour: grey for
`not_recorded`, ink for `recorded`, `in_progress` and `not_reached`, green for
`reached` and `on_target`, honey for `over`.
"""

from datetime import date
from decimal import Decimal
from typing import TYPE_CHECKING
from uuid import UUID

from pydantic import BaseModel

from koach.domain.habit_progress import Gap, State
from koach.domain.recent_record import Mark
from koach.dtos.seasons import TargetOut

if TYPE_CHECKING:
    from koach.services.progress import HabitProgress, ProgressView


class ReadingOut(BaseModel):
    state: State
    # A check-in's answer; null when not answered (SEA-5).
    answer: bool | None
    value: Decimal | None
    estimated: bool
    incomplete: bool
    # What lacks a value, such as {"meal": 1}: "1 meal without portions".
    gaps: dict[Gap, int]


class RecordMarkOut(BaseModel):
    period_start: date
    period_end: date
    # Null before the habit started or after it ended: no mark.
    mark: Mark | None


class HabitProgressOut(BaseModel):
    habit_id: UUID
    period_start: date
    period_end: date
    target: TargetOut | None
    progress: ReadingOut
    # Oldest first, ending with this period: 7 days or 4 weeks.
    record: list[RecordMarkOut]
    # Consecutive reached days or weeks through this period, skipping off
    # days; the period in progress counts once reached (T87). Null when the
    # habit has nothing to reach: no target and not a check-in.
    streak: int | None


class ProgressOut(BaseModel):
    """The current season's habits for the periods holding `on`.

    `season_id` is null, with no habits, when no season is current.
    """

    season_id: UUID | None
    on: date
    habits: list[HabitProgressOut]


def _habit_out(found: "HabitProgress") -> HabitProgressOut:
    reading = found.reading
    return HabitProgressOut(
        habit_id=found.habit.id,
        period_start=found.period_start,
        period_end=found.period_end,
        target=None if found.target is None else TargetOut.model_validate(found.target),
        progress=ReadingOut(
            state=reading.state,
            answer=reading.answer,
            value=reading.value,
            estimated=reading.estimated,
            incomplete=reading.incomplete,
            gaps=reading.gaps,
        ),
        record=[
            RecordMarkOut(period_start=p.first, period_end=p.last, mark=p.mark)
            for p in found.record
        ],
        streak=found.streak,
    )


def progress_out(view: "ProgressView") -> ProgressOut:
    return ProgressOut(
        season_id=view.season_id,
        on=view.on,
        habits=[_habit_out(h) for h in view.habits],
    )
