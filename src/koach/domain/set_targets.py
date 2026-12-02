"""Set targets: one intended set, and the rule that it fits its exercise (TDD 5.6).

A set target states the amount its exercise is measured by: reps (exact, a
range, or as many as possible), a time, or a distance. Load works for any
exercise. A `CHECK` cannot read the exercise's row, so the service enforces the
rule through here, for the person's form and an agent's tool call alike
(constitution 3.2).

Reps: exact is `reps_min == reps_max`, a range is `reps_min < reps_max`, and
as many as possible is `amrap`, with `reps_min` as an optional floor.

A run is a distance exercise whose set targets are its segments (T73): each
states its distance, or its time (a 2:00 jog), may carry a target pace range
in seconds per km (both ends, the faster first), and a label: warm-up, rep,
jog or cool-down. A pace is only for a distance exercise.

A load is absolute, in kg, or a percentage (TRN-7, R2) that resolves on read
against a training max or the estimated one-rep max (domain/percent_load.py).
Only an exercise measured by reps has either, and a bodyweight-plus-added one
has no estimated one-rep max (TRN-6), so a percentage is refused on both
(TDD R2 5.4, Q16 default, awaiting Matt).
"""

from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

from koach.domain.training import LoadConvention, MeasuredBy, SetType

LoadKind = Literal["absolute", "percent"]
SegmentLabel = Literal["warm_up", "rep", "jog", "cool_down"]


@dataclass(frozen=True)
class SetTarget:
    set_type: SetType = "working"
    reps_min: int | None = None
    reps_max: int | None = None
    amrap: bool = False
    duration_seconds: int | None = None
    distance_m: Decimal | None = None
    load_kind: LoadKind | None = None
    load_kg: Decimal | None = None
    load_percent: Decimal | None = None
    rest_seconds: int | None = None
    pace_min_s_per_km: Decimal | None = None
    pace_max_s_per_km: Decimal | None = None
    label: SegmentLabel | None = None


def _states(target: SetTarget) -> set[MeasuredBy]:
    stated: set[MeasuredBy] = set()
    if target.reps_min is not None or target.reps_max is not None or target.amrap:
        stated.add("reps")
    if target.duration_seconds is not None:
        stated.add("time")
    if target.distance_m is not None:
        stated.add("distance")
    return stated


def problem(
    measured_by: MeasuredBy, load_convention: LoadConvention, target: SetTarget
) -> str | None:
    """Why `target` doesn't fit an exercise measured and loaded so, or None."""
    if target.load_kind == "percent":
        if measured_by != "reps":
            return "a percentage needs a one-rep max, which only reps exercises have"
        if load_convention == "bodyweight_plus":
            return "a bodyweight-plus exercise takes its added load, not a percentage"
    paced = target.pace_min_s_per_km is not None or target.pace_max_s_per_km is not None
    if paced and measured_by != "distance":
        return "a pace is only for a distance exercise, such as Run"
    if paced and (
        target.pace_min_s_per_km is None
        or target.pace_max_s_per_km is None
        or not 0 < target.pace_min_s_per_km <= target.pace_max_s_per_km
    ):
        return "give a pace range, the faster pace first, as in 7:35–7:45"
    stated = _states(target)
    # A distance exercise's segment may be timed instead, as a 2:00 jog (T73).
    allowed = {measured_by, "time"} if measured_by == "distance" else {measured_by}
    if stated - allowed:
        return f"it is measured by {measured_by}, so a set states only that"
    if len(stated) > 1:
        return "give its distance or its time, not both"
    if not stated:
        return {
            "reps": "give its reps, a range, or as many as possible",
            "time": "give its time",
            "distance": "give its distance or time",
        }[measured_by]
    if target.amrap and target.reps_max is not None:
        return "as many as possible takes no most reps"
    if not target.amrap and (target.reps_min is None) != (target.reps_max is None):
        return "give the fewest and most reps, the same for an exact number"
    if (
        target.reps_min is not None
        and target.reps_max is not None
        and target.reps_min > target.reps_max
    ):
        return "the fewest reps can't be more than the most"
    return None
