"""Exercises and recorded sets: their closed lists and the measured-by rule (TDD 5.6).

An exercise is measured by reps, time or distance; a distance one's set may
also give its time (T73). A recorded set may leave every value unknown
(constitution 1.1, 1.8), but refuses a field its exercise is not measured
by. A `CHECK` cannot read the exercise's row, so the service enforces the
rule through here, for the person's form and an agent's tool call alike
(constitution 3.2).

Distances are stored in metres, exactly (constitution 6.2, U9).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

ActivityType = Literal["strength", "ride", "run", "walk", "ruck", "other"]
LoadConvention = Literal["total", "per_hand", "bodyweight_plus"]
LoadUnit = Literal["kg", "lb"]
MeasuredBy = Literal["reps", "time", "distance"]
SetType = Literal["warm_up", "working"]
DistanceUnit = Literal["m", "km", "mi", "yd", "ft"]

# The exact number of metres in one of each unit.
_METRES: dict[DistanceUnit, Decimal] = {
    "m": Decimal(1),
    "km": Decimal(1000),
    "mi": Decimal("1609.344"),
    "yd": Decimal("0.9144"),
    "ft": Decimal("0.3048"),
}


def metres(value: Decimal, unit: DistanceUnit) -> Decimal:
    """`value` in `unit`, exactly, in metres: 1 mi is 1609.344 m."""
    return value * _METRES[unit]


# The field each way of measuring a set uses; a set states at most one of them.
_FIELDS: dict[MeasuredBy, str] = {
    "reps": "reps",
    "time": "duration_seconds",
    "distance": "distance_m",
}


@dataclass(frozen=True)
class SetValues:
    """What a recorded set holds; None is unknown, never zero (1.1)."""

    set_type: SetType = "working"
    reps: int | None = None
    duration_seconds: int | None = None
    distance_m: Decimal | None = None
    load_kg: Decimal | None = None
    effort: int | None = None


@dataclass(frozen=True)
class Split:
    """One split of a session: its time over its distance, both known.

    Mile splits are 1609.344 m, the last often shorter (the 0.2 mi left
    over); each split keeps its own distance, so another split length, such
    as 800 m, is only a different distance.
    """

    duration_seconds: int
    distance_m: Decimal


def refused_fields(measured_by: MeasuredBy, values: SetValues) -> list[str]:
    """The fields a set states that its exercise is not measured by.

    Empty when the set fits, including a set with every value unknown. Load and
    effort fit every exercise, and a distance exercise's set may give its time
    too, so a run segment has a pace (T73).
    """
    allowed = {measured_by, "time"} if measured_by == "distance" else {measured_by}
    return [
        field
        for by, field in _FIELDS.items()
        if by not in allowed and getattr(values, field) is not None
    ]


def suggests_progression(
    activity_type: ActivityType, sets: Sequence[SetValues]
) -> bool:
    """Whether a session is followed by a progression suggestion (TDD R2 7, Q8).

    A strength session with at least one working set whose reps are known.
    """
    return activity_type == "strength" and any(
        s.set_type == "working" and s.reps is not None for s in sets
    )


# A person's own form cues on an exercise (`exercises.form_cues`): a short list
# read mid-set, so few and brief. An empty list hides every cue.
MAX_FORM_CUES = 6
MAX_FORM_CUE_LENGTH = 80


def form_cues(given: Sequence[str]) -> list[str]:
    """A person's cues as kept: trimmed, blanks dropped, in their order.

    Raises ValueError, saying why, for more than `MAX_FORM_CUES` cues or a cue
    longer than `MAX_FORM_CUE_LENGTH` characters.
    """
    cues = [cue.strip() for cue in given if cue.strip()]
    if len(cues) > MAX_FORM_CUES:
        raise ValueError(f"at most {MAX_FORM_CUES} cues")
    if any(len(cue) > MAX_FORM_CUE_LENGTH for cue in cues):
        raise ValueError(f"each cue at most {MAX_FORM_CUE_LENGTH} characters")
    return cues
