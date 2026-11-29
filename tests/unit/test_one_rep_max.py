"""Estimated one-rep max by Epley (TRN-6, TDD 7).

Expected values are worked by hand: load × (1 + reps ÷ 30), to the hundredth.
"""

from decimal import Decimal

import pytest

from koach.domain.one_rep_max import estimated_one_rep_max
from koach.domain.training import SetValues, refused_fields


@pytest.mark.parametrize(
    ("load", "reps", "expected"),
    [
        ("100", 5, "116.67"),  # 100 × 7/6 = 116.666…
        ("100", 1, "103.33"),  # a single counts: 100 × 31/30
        ("60", 10, "80.00"),  # the top of the range still counts
        ("140.6136347", 3, "154.67"),  # 310 lb, stored exactly in kg
    ],
)
def test_epley_on_a_working_set(load, reps, expected):
    assert estimated_one_rep_max(Decimal(load), reps, "working") == Decimal(expected)


@pytest.mark.parametrize(
    ("load", "reps", "set_type"),
    [
        ("100", 11, "working"),  # above 10 reps
        ("100", 0, "working"),  # no reps done
        ("100", 5, "warm_up"),
        (None, 5, "working"),  # unknown load is not 0
        ("100", None, "working"),  # unknown reps
    ],
)
def test_sets_that_give_no_estimate(load, reps, set_type):
    value = None if load is None else Decimal(load)
    assert estimated_one_rep_max(value, reps, set_type) is None


def test_a_set_refuses_a_field_its_exercise_is_not_measured_by():
    carry = SetValues(distance_m=Decimal(40), load_kg=Decimal(32))
    assert refused_fields("reps", carry) == ["distance_m"]
    assert refused_fields("distance", carry) == []
    assert refused_fields("time", SetValues(reps=5)) == ["reps"]
    # Every value unknown fits every exercise (constitution 1.1, 1.8).
    for by in ("reps", "time", "distance"):
        assert refused_fields(by, SetValues()) == []
