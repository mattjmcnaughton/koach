"""A habit's recent record: one quiet mark per period (SEA-11, TDD 5.2).

The same progress function (7.1) run over the last 7 days of a day habit or
the last 4 weeks of a week habit, ending with the period holding `on`, and
reduced to one mark each. It is computed on read and counts no run of misses
(SEA-12); a habit's streak is its own read (`domain.series`, T87):
- the period in progress is marked from what is recorded so far;
- a check-in answered No is recorded but not reached;
- a count with an at-most target and no entries is reached once its period is
  over, and not recorded until then;
- a day habit's off day is marked off (PLAN-9);
- a period the habit does not show in, such as one before it started, has no
  mark (None).
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal

from koach.domain.habit_progress import HabitRule, Log, Reading, habit_progress
from koach.domain.seasons import Target, period_of, shows_in

Mark = Literal["reached", "recorded", "not_recorded", "off"]

PERIODS = {"day": 7, "week": 4}


@dataclass(frozen=True)
class RecordedPeriod:
    first: date
    last: date
    mark: Mark | None
    reading: Reading | None


def mark_of(reading: Reading) -> Mark:
    """Reached, recorded but not reached, not recorded, or off (SEA-11)."""
    if reading.state == "off":
        return "off"
    if reading.state in ("reached", "on_target"):
        return "reached"
    if reading.state == "not_recorded" or (
        reading.answer is None and reading.entries == 0
    ):
        return "not_recorded"
    return "recorded"


def periods(
    rule: HabitRule, on: date, count: int | None = None
) -> list[tuple[date, date]]:
    """The record's periods, oldest first, ending with the one holding `on`:
    `count` of them, or the recent record's 7 days or 4 weeks."""
    step = timedelta(days=1 if rule.period == "day" else 7)
    if count is None:
        count = PERIODS[rule.period]
    return [
        period_of(rule.period, on - step * back) for back in range(count - 1, -1, -1)
    ]


def recent_record(
    rule: HabitRule,
    on: date,
    *,
    started_on: date,
    ended_on: date | None,
    target_on: Callable[[date], Target | None],
    answer_for: Callable[[date], bool | None],
    log: Log,
    today: date,
    count: int | None = None,
) -> Sequence[RecordedPeriod]:
    """Each period's mark. `target_on(last)` and `answer_for(first)` look them up;
    `count` periods back, or the recent record's (T87 reads the whole season)."""
    found: list[RecordedPeriod] = []
    for first, last in periods(rule, on, count):
        if not shows_in(rule.period, first, started_on, ended_on):
            found.append(RecordedPeriod(first, last, None, None))
            continue
        reading = habit_progress(
            rule,
            first,
            last,
            target=target_on(last),
            answer=answer_for(first),
            log=log,
            today=today,
        )
        found.append(RecordedPeriod(first, last, mark_of(reading), reading))
    return found
