"""Resolving a percentage load: every row of TDD R2 5.4's table (T47, TRN-7).

Expected values are worked out by hand: Epley gives 100 kg × 5 = 116.67 and
110 kg × 3 = 121.00; 1 lb is 0.45359237 kg exactly. The load is exact, in kg,
as a `Decimal`; display rounding (≈ 160 lb) is the browser's (Q7 default).
"""

from datetime import date
from decimal import Decimal

import pytest

from koach.domain.percent_load import PercentLoad, resolve
from koach.domain.personal_records import DatedSet
from koach.domain.training import SetValues

LB = Decimal("0.45359237")
TM_215 = (date(2026, 11, 2), Decimal(215) * LB)
TM_220 = (date(2026, 12, 1), Decimal(220) * LB)
NOV_23, NOV_29 = date(2026, 11, 23), date(2026, 11, 29)


def _set(day: date, kg: str, reps: int, set_type="working") -> DatedSet:
    return DatedSet(
        day, day, SetValues(set_type=set_type, reps=reps, load_kg=Decimal(kg))
    )


UNKNOWN = PercentLoad()


@pytest.mark.parametrize(
    ("percent", "on", "today", "maxes", "sets", "expected"),
    [
        pytest.param(
            "75",
            NOV_23,
            NOV_29,
            [TM_215],
            [],
            PercentLoad("training_max", TM_215[1], Decimal(215) * LB * Decimal("0.75")),
            id="training max 215 lb: 161.25 lb",
        ),
        pytest.param(
            "75",
            NOV_23,
            NOV_29,
            [TM_215, TM_220],
            [],
            PercentLoad("training_max", TM_215[1], Decimal(215) * LB * Decimal("0.75")),
            id="a later max leaves 23 Nov reading 215 lb",
        ),
        pytest.param(
            "75",
            date(2026, 12, 7),
            NOV_29,
            [TM_215, TM_220],
            [],
            PercentLoad("training_max", TM_220[1], Decimal(165) * LB),
            id="7 Dec reads 220 lb: 165 lb",
        ),
        pytest.param(
            "80",
            NOV_23,
            NOV_23,
            [],
            [_set(date(2026, 11, 10), "100", 5), _set(date(2026, 11, 20), "110", 3)],
            PercentLoad("estimated_one_rep_max", Decimal("121.00"), Decimal("96.8")),
            id="best estimate 121 kg: 96.8 kg",
        ),
        pytest.param(
            "80",
            NOV_23,
            NOV_29,
            [],
            # A heavier set after the window ends (22 Nov) does not count.
            [_set(date(2026, 11, 20), "110", 3), _set(date(2026, 11, 25), "150", 1)],
            PercentLoad("estimated_one_rep_max", Decimal("121.00"), Decimal("96.8")),
            id="today 29 Nov: the window still ends 22 Nov",
        ),
        pytest.param(
            "80",
            NOV_23,
            NOV_29,
            [],
            [_set(date(2026, 9, 20), "130", 1)],
            UNKNOWN,
            id="20 Sep is before the window opens on 28 Sep",
        ),
        pytest.param(
            "80",
            NOV_23,
            NOV_29,
            [],
            [_set(date(2026, 9, 28), "100", 1), _set(date(2026, 9, 27), "200", 1)],
            PercentLoad("estimated_one_rep_max", Decimal("103.33"), Decimal("82.664")),
            id="28 Sep is the window's first day; 27 Sep is outside",
        ),
        pytest.param(
            "80",
            NOV_23,
            NOV_29,
            [],
            [_set(NOV_23, "140", 1)],
            UNKNOWN,
            id="ignores 23 Nov's own sets",
        ),
        pytest.param(
            "80",
            date(2026, 12, 14),
            NOV_29,
            [],
            [_set(date(2026, 11, 26), "110", 3)],
            PercentLoad("estimated_one_rep_max", Decimal("121.00"), Decimal("96.8")),
            id="a future workout uses the window before today",
        ),
        pytest.param(
            "80",
            NOV_23,
            NOV_29,
            [],
            [_set(date(2026, 11, 20), "110", 3, "warm_up")],
            UNKNOWN,
            id="a warm-up alone gives no estimate",
        ),
    ],
)
def test_a_percentage_resolves_as_the_table_says(
    percent, on, today, maxes, sets, expected
):
    assert resolve(Decimal(percent), on, today, maxes, sets) == expected


def test_a_training_max_from_the_day_itself_applies_that_day():
    assert resolve(Decimal(50), TM_215[0], NOV_29, [TM_215], []).basis == (
        "training_max"
    )


def test_the_training_max_wins_over_a_heavier_estimate():
    # The person's number is theirs (constitution 1.6): 215 lb, not 121 kg.
    found = resolve(
        Decimal(75), NOV_23, NOV_29, [TM_215], [_set(date(2026, 11, 20), "110", 3)]
    )
    assert (found.basis, found.basis_kg) == ("training_max", TM_215[1])
