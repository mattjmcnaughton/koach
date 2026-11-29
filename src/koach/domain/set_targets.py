"""Set targets: one intended set, and the rule that it fits its exercise (TDD 5.6).

A set target states the amount its exercise is measured by: reps (exact, a
range, or as many as possible), a time, or a distance. Load works for any
exercise. A `CHECK` cannot read the exercise's row, so the service enforces the
rule through here, for the person's form and an agent's tool call alike
(constitution 3.2).

Reps: exact is `reps_min == reps_max`, a range is `reps_min < reps_max`, and
as many as possible is `amrap`, with `reps_min` as an optional floor. A
percentage load comes in R2 (TRN-7), so R1 refuses it here; the table already
has its columns.
"""

from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

from koach.domain.training import MeasuredBy, SetType

LoadKind = Literal["absolute", "percent"]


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


def _states(target: SetTarget) -> set[MeasuredBy]:
    stated: set[MeasuredBy] = set()
    if target.reps_min is not None or target.reps_max is not None or target.amrap:
        stated.add("reps")
    if target.duration_seconds is not None:
        stated.add("time")
    if target.distance_m is not None:
        stated.add("distance")
    return stated


def problem(measured_by: MeasuredBy, target: SetTarget) -> str | None:
    """Why `target` doesn't fit an exercise measured by `measured_by`, or None."""
    if target.load_kind == "percent":
        return "percentage loads come in a later release; give the load itself"
    stated = _states(target)
    if stated - {measured_by}:
        return f"it is measured by {measured_by}, so a set states only that"
    if not stated:
        return {
            "reps": "give its reps, a range, or as many as possible",
            "time": "give its time",
            "distance": "give its distance",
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
