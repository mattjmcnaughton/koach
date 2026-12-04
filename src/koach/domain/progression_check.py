"""Whether a session earns a progression step, decided in code (tailoring spike).

Pure. The agent used to judge every rep, pace and effort itself and missed
some (a deadlift that earned a step, a 10% deload). Here code decides each
exercise's verdict from what was planned and done and the session's effort,
by Matt's thresholds; the person's rule text still sets how big a step is,
and may be stricter, such as holding a run when any one rep is slow.

Lifts: a working set below its planned reps or load is a miss, and the load
repeats; a miss in the session before too means deload. Every rep hit: effort
8 or lower (or unknown) steps, 9 holds, 10 repeats.

Runs: the reps' total time over their total distance (a steady run's splits,
the last shorter split by its distance) against the planned range. Slower
than the range holds. In range or faster: effort 7 or lower steps, 8 holds,
9 or more holds; unknown effort holds, since unknown is never easy (1.1).
A rep with an unknown time or distance leaves the pace unknown.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

Verdict = Literal["step", "hold", "repeat", "deload", "unknown"]


@dataclass(frozen=True)
class LiftSet:
    """One planned working set and what was done; None is unknown."""

    planned_reps: int | None
    planned_load_kg: Decimal | None
    reps: int | None
    load_kg: Decimal | None


@dataclass(frozen=True)
class Check:
    verdict: Verdict
    why: str


def missed(s: LiftSet) -> bool:
    if s.planned_reps is not None and (s.reps is None or s.reps < s.planned_reps):
        return True
    return (
        s.planned_load_kg is not None
        and s.load_kg is not None
        and s.load_kg < s.planned_load_kg
    )


def lift_check(
    sets: Sequence[LiftSet], effort: int | None, missed_before: bool = False
) -> Check:
    """One lift's verdict from its planned working sets and the session's effort."""
    if not sets:
        return Check("unknown", "no planned working sets to compare")
    misses = sum(missed(s) for s in sets)
    if misses:
        if missed_before:
            return Check(
                "deload",
                f"missed reps in {misses} of {len(sets)} sets, and last time too",
            )
        return Check("repeat", f"missed reps in {misses} of {len(sets)} sets")
    if effort is None or effort <= 8:
        why = "every rep hit" + ("" if effort is None else f" at effort {effort}")
        return Check("step", why)
    if effort == 9:
        return Check("hold", "every rep hit, but at effort 9")
    return Check("repeat", f"every rep hit, but at effort {effort}")


def average_pace(
    times: Sequence[tuple[int | None, Decimal | None]],
) -> Decimal | None:
    """Total seconds over total km of (seconds, metres); None if any is unknown."""
    seconds, metres = Decimal(0), Decimal(0)
    for t, m in times:
        if t is None or not m:
            return None
        seconds += t
        metres += m
    return seconds * 1000 / metres if metres else None


def run_check(
    average_s_per_km: Decimal | None,
    range_s_per_km: tuple[Decimal, Decimal],
    effort: int | None,
) -> Check:
    """A run's verdict from its average pace against its planned range."""
    if average_s_per_km is None:
        return Check("unknown", "a rep's time or distance is unknown")
    _, slowest = range_s_per_km
    if average_s_per_km > slowest:
        return Check("hold", "average pace slower than the range")
    if effort is None:
        return Check("hold", "average pace in range, but effort not recorded")
    if effort <= 7:
        return Check("step", f"average pace in range at effort {effort}")
    return Check("hold", f"average pace in range, but at effort {effort}")
