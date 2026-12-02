"""The weekly review's habit hits and plan states (T77, core refactor plan 3).

Pure, with no database (constitution 3.2). The review reads only; nothing
here is stored (1.6).

**A habit's hits follow the streak rule** Matt set on 2 Dec (plan 4.6), so the
review and T87's streaks agree on what a period counts as:

- a period wholly on planned off days is **off**: it is neither a hit nor a
  miss. For a day habit that is its off day; for a week habit, a week whose
  every day is an off day;
- a past period that was reached is a **hit**; one short of its target, or
  over its limit, is a **miss**, and so is one with nothing recorded. Not
  recorded stays its own mark, never shown as a failure (1.1);
- a past period with a value but nothing to judge it by (no target, or an
  amount whose gap could still change the verdict) is **recorded** and
  judged by nothing: unknown is never a miss;
- the period still in progress counts only once it's reached: an at-least
  target met or a check-in answered Yes. Staying under a limit isn't reached
  until the period ends. Until then it is **in progress** and judged by
  nothing;
- a period still to come is **upcoming**; one the habit doesn't run in, or a
  week that began before the habit started, has no hit at all.

**A plan item's state** is its outcome, or, without one, `unrecorded` once
its date has passed and `planned` until then. Unrecorded is never skipped
(1.1).
"""

from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal

from koach.domain.plans import OutcomeKind
from koach.domain.recent_record import RecordedPeriod

Hit = Literal[
    "reached", "missed", "not_recorded", "recorded", "off", "in_progress", "upcoming"
]
PlanState = OutcomeKind | Literal["unrecorded", "planned"]

# The hits that judge a period: reached, or one of the two misses.
_JUDGED: tuple[Hit, ...] = ("reached", "missed", "not_recorded")


@dataclass(frozen=True)
class PeriodHit:
    first: date
    last: date
    # None for a period the habit doesn't run in.
    hit: Hit | None


def _all_off(first: date, last: date, off_days: Collection[date]) -> bool:
    return all(
        first + timedelta(days=i) in off_days for i in range((last - first).days + 1)
    )


def hit_of(
    period: RecordedPeriod, today: date, off_days: Collection[date], started_on: date
) -> Hit | None:
    """How one period of a habit started on `started_on` counts (see the module)."""
    if period.mark is None or period.reading is None or period.first < started_on:
        return None
    if period.first > today:
        return "upcoming"
    if period.mark == "off" or _all_off(period.first, period.last, off_days):
        return "off"
    state = period.reading.state
    if period.last >= today:
        return "reached" if state == "reached" else "in_progress"
    if period.mark == "reached":
        return "reached"
    if period.mark == "not_recorded":
        return "not_recorded"
    return "missed" if state in ("not_reached", "over") else "recorded"


def hit_rate(hits: Sequence[PeriodHit]) -> tuple[int, int]:
    """Hits out of the periods judged: off, in progress and upcoming periods
    are left out of both, so an off day neither helps nor hurts."""
    judged = [p for p in hits if p.hit in _JUDGED]
    return sum(1 for p in judged if p.hit == "reached"), len(judged)


def plan_state(outcome: OutcomeKind | None, on: date, today: date) -> PlanState:
    """A plan item's outcome, or unrecorded once its date has passed."""
    if outcome is not None:
        return outcome
    return "unrecorded" if on < today else "planned"
