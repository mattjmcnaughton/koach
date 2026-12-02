"""Chart series and habit streaks, worked out from the log (T87, plan 4.6).

Pure, with no database (constitution 3.2), and computed on every read, never
stored (1.6). The app's charts and the agent's (T86) read the same series, so
a chart can't show a number the log doesn't hold.

**Unknown is never zero** (1.1): a day with no reading has no point, so the
chart draws a gap. A count, such as sessions in a week, is 0 with none
(SEA-6).

**A habit's streak** (Matt, 2 Dec: "I do like the idea of streaks as long as
we respect planned off days") counts the consecutive reached periods, days for
a day habit and weeks for a week habit, back from the latest. Each period is
counted by the same rule as the weekly review's hits (`weekly_review.hit_of`):

- a period wholly on planned off days (a pause is a run of off days,
  PLAN-12) is skipped: it neither breaks nor extends the streak;
- a past period that wasn't reached breaks it, and so does one with nothing
  recorded; a value nothing can judge yet (a gap that could change the
  verdict) is skipped, since unknown is never a miss;
- the period in progress counts once it's reached, and never breaks it;
- the streak stops at the habit's first period.

A broken streak is just the new count: no red and no alert (design.md).
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Literal
from uuid import UUID

from koach.domain.dates import week_of
from koach.domain.food import Nutrient
from koach.domain.goal_status import (
    DayValue,
    RunFact,
    SetFact,
    best_times,
    pace_s_per_km,
)
from koach.domain.habit_progress import HabitRule, Log, habit_progress
from koach.domain.one_rep_max import estimated_one_rep_max
from koach.domain.recent_record import RecordedPeriod
from koach.domain.seasons import ActivityType, Target
from koach.domain.weekly_review import Hit, PeriodHit, hit_rate

SeriesKind = Literal[
    "goal",
    "exercise_best",
    "exercise_e1rm",
    "run_pace",
    "body_weight",
    "nutrient",
    "habit",
    "sessions",
]


@dataclass(frozen=True)
class SeriesQuery:
    """What to chart: a kind, what it reads, and the days (None: the default)."""

    kind: SeriesKind
    goal_id: UUID | None = None
    exercise_id: UUID | None = None
    habit_id: UUID | None = None
    nutrient: Nutrient | None = None
    activity_type: ActivityType | None = None
    distance_m: Decimal | None = None
    start: date | None = None
    end: date | None = None


# The hits that skip a period: neither a break nor a hit. `recorded` is a value
# nothing can judge yet, and unknown is never a miss (1.1), as the weekly
# review's hit rate leaves it out too. None is a period the habit doesn't run
# in: after it ended it's skipped, and before it started there is nothing older.
_SKIPPED: tuple[Hit | None, ...] = ("off", "in_progress", "upcoming", "recorded", None)


def streak(hits: Sequence[Hit | None]) -> int:
    """Consecutive reached periods, counted back from the newest (see module)."""
    count = 0
    for hit in reversed(hits):
        if hit in _SKIPPED:
            continue
        if hit != "reached":
            break
        count += 1
    return count


@dataclass(frozen=True)
class Point:
    """One point of a series: a day, or a week's Monday."""

    on: date
    value: Decimal
    estimated: bool = False
    # A known sum with a gap ("650+"): something matching lacks the value.
    incomplete: bool = False
    # A bar's own target: a week habit's in force that week, or for a day
    # habit the days judged that week ("2 of 6").
    target: Decimal | None = None
    # Whether a bar reached its target, by the habit's own rule, so an "at
    # most" limit reads the right way; None for a line's point.
    reached: bool | None = None


def points(values: Iterable[DayValue], first: date, last: date) -> list[Point]:
    """The days' values from `first` to `last`, oldest first."""
    return [
        Point(v.day, v.value, v.estimated)
        for v in sorted(values, key=lambda v: v.day)
        if first <= v.day <= last
    ]


def e1rm_per_day(sets: Iterable[SetFact], exercise_id: UUID) -> list[DayValue]:
    """Per day, the best estimated one-rep max of the exercise's working sets."""
    best: dict[date, Decimal] = {}
    for s in sets:
        if s.exercise_id != exercise_id or s.warm_up:
            continue
        found = estimated_one_rep_max(s.load, s.reps, "working")
        if found is not None and (s.day not in best or found > best[s.day]):
            best[s.day] = found
    return [DayValue(day, value) for day, value in sorted(best.items())]


def pace_per_day(runs: Iterable[RunFact], distance_m: Decimal) -> list[DayValue]:
    """Per day, the best pace in seconds per km over runs at least `distance_m`."""
    return [
        DayValue(v.day, pace_s_per_km(v.value, distance_m), v.estimated)
        for v in best_times(runs, distance_m)
    ]


def nutrient_per_day(
    nutrient: Nutrient, log: Log, first: date, last: date, today: date
) -> list[Point]:
    """Per day, the nutrient's known total, by the same sum a habit reads.

    A day with no meal, or none with the value known, has no point.
    """
    rule = HabitRule(
        period="day", measure="amount", matcher="nutrient", nutrient=nutrient
    )
    found: list[Point] = []
    day = first
    while day <= last:
        reading = habit_progress(
            rule, day, day, target=None, answer=None, log=log, today=today
        )
        if reading.value is not None:
            found.append(
                Point(day, reading.value, reading.estimated, reading.incomplete)
            )
        day += timedelta(days=1)
    return found


def mondays(first: date, last: date) -> list[date]:
    """The Monday of each week from the one holding `first` to `last`'s."""
    monday, _ = week_of(first)
    found = []
    while monday <= last:
        found.append(monday)
        monday += timedelta(days=7)
    return found


def sessions_per_week(training: Iterable[date], first: date, last: date) -> list[Point]:
    """Each week's finished sessions, by its Monday; 0 with none (SEA-6)."""
    days = [d for d in training if first <= d <= last]
    return [
        Point(m, Decimal(sum(1 for d in days if m <= d <= m + timedelta(days=6))))
        for m in mondays(first, last)
    ]


def day_habit_weeks(hits: Sequence[PeriodHit]) -> list[Point]:
    """A day habit's hits per week against the days judged that week.

    A week where nothing was recorded on any judged day has no point, never
    a bar at 0 (1.1).
    """
    found: list[Point] = []
    if not hits:
        return found
    for monday in mondays(hits[0].first, hits[-1].first):
        week = [p for p in hits if monday <= p.first <= monday + timedelta(days=6)]
        if not any(p.hit in ("reached", "missed", "recorded") for p in week):
            continue
        reached, judged = hit_rate(week)
        found.append(
            Point(
                monday,
                Decimal(reached),
                target=Decimal(judged),
                reached=reached == judged,
            )
        )
    return found


def week_habit_points(
    record: Iterable[tuple[RecordedPeriod, Target | None, Hit | None]],
) -> list[Point]:
    """A week habit's value each week against the target in force that week,
    reached by its hit (T77's rule).

    A check-in answered Yes is 1 against 1, No is 0. A week that is off, not
    answered, with nothing known, or that began before the habit has no point
    (1.1).
    """
    found: list[Point] = []
    for period, target, hit in record:
        reading = period.reading
        if reading is None or hit is None or hit == "off":
            continue
        reached = hit == "reached"
        if reading.answer is not None:
            found.append(
                Point(
                    period.first,
                    Decimal(reading.answer),
                    target=Decimal(1),
                    reached=reached,
                )
            )
        elif reading.value is not None:
            found.append(
                Point(
                    period.first,
                    reading.value,
                    reading.estimated,
                    reading.incomplete,
                    None if target is None else target.value,
                    reached,
                )
            )
    return found
