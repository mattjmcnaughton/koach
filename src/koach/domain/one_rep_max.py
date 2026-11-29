"""The estimated one-rep max, by Epley (TRN-6, TDD 7, constitution 1.6).

load × (1 + reps ÷ 30), on a recorded working set of 1 to 10 reps with both
reps and load known. It is derived on read, never entered or stored. Exercises
measured by time or distance, and bodyweight-plus-added exercises, have none;
`personal_records` decides that from the exercise.
"""

from decimal import ROUND_HALF_UP, Decimal

from koach.domain.training import SetType

# Above this many reps the estimate overstates strength, so the set gives none.
MAX_REPS = 10
_CENTS = Decimal("0.01")


def estimated_one_rep_max(
    load_kg: Decimal | None, reps: int | None, set_type: SetType
) -> Decimal | None:
    """The estimate in kg, to the hundredth, or None when the set gives none.

    100 kg × 5 is 116.67 kg. A warm-up, a set above 10 reps or below 1, and a
    set with its reps or load unknown give none (constitution 1.1).
    """
    if set_type != "working" or load_kg is None or reps is None:
        return None
    if not 1 <= reps <= MAX_REPS:
        return None
    estimate = load_kg * (1 + Decimal(reps) / 30)
    return estimate.quantize(_CENTS, rounding=ROUND_HALF_UP)
