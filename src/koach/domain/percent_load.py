"""Resolving a percentage load (TRN-7, TRN-7a, TDD R2 5.4, constitution 1.6, 1.7).

A set target can state its load as a percentage. On every read of a template or
planned workout it resolves against, for a planned workout dated `on`:

1. the training max whose `effective_from` is the latest on or before `on`;
2. otherwise the best estimated one-rep max (TRN-6) from working sets recorded
   on the 56 days before `basis_day = min(on, today)`, that is `basis_day − 56`
   to `basis_day − 1`, so a day's own sets never count for it;
3. otherwise unknown, never a guess (constitution 1.1).

A template has no date, so it resolves as of today. Nothing resolved is stored:
a later training max never changes how an earlier planned workout reads (1.7).
The load is exact, in kg; rounding is for display only, in the browser.

Only an exercise measured by reps that is not bodyweight plus added takes a
percentage (domain/set_targets.py), so every exercise that reaches here has an
estimated one-rep max to look for.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Literal

from koach.domain.one_rep_max import estimated_one_rep_max
from koach.domain.personal_records import DatedSet

# The days before the basis day whose sets give an estimated one-rep max.
WINDOW_DAYS = 56

Basis = Literal["training_max", "estimated_one_rep_max"]


@dataclass(frozen=True)
class PercentLoad:
    """What a percentage resolves to; every field None when it is unknown."""

    basis: Basis | None = None
    basis_kg: Decimal | None = None
    load_kg: Decimal | None = None


def window(on: date, today: date) -> tuple[date, date]:
    """The first and last day whose sets count for a workout on `on`."""
    basis_day = min(on, today)
    return basis_day - timedelta(days=WINDOW_DAYS), basis_day - timedelta(days=1)


def resolve(
    percent: Decimal,
    on: date,
    today: date,
    training_maxes: Iterable[tuple[date, Decimal]],
    sets: Iterable[DatedSet],
) -> PercentLoad:
    """`percent` of the exercise's basis for a workout on `on`, in kg exactly.

    `training_maxes` are `(effective_from, load_kg)`; `sets` the exercise's
    recorded sets with their dates.
    """
    in_force = [(day, kg) for day, kg in training_maxes if day <= on]
    if in_force:
        _, kg = max(in_force, key=lambda found: found[0])
        return PercentLoad("training_max", kg, kg * percent / 100)
    first, last = window(on, today)
    estimates = [
        estimate
        for s in sets
        if first <= s.local_date <= last
        and (
            estimate := estimated_one_rep_max(
                s.values.load_kg, s.values.reps, s.values.set_type
            )
        )
        is not None
    ]
    if not estimates:
        return PercentLoad()
    best = max(estimates)
    return PercentLoad("estimated_one_rep_max", best, best * percent / 100)
