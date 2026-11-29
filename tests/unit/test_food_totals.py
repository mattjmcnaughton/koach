"""A meal's totals from its portions (FOOD-1, constitution 1.1, 1.5)."""

from decimal import Decimal

from koach.domain.food import NUTRIENTS, portion_totals


def _portion(marks=(), **values):
    nutrients = dict.fromkeys(NUTRIENTS)
    nutrients.update({k: Decimal(v) for k, v in values.items()})
    return nutrients, frozenset(marks)


def test_known_values_add_up_and_unknown_is_neither_zero_nor_dropped():
    totals = portion_totals(
        [
            _portion(calories="150", protein="5", carbs="27.5"),
            _portion(calories="100", protein="17"),
        ]
    )
    assert totals.values == {
        "calories": Decimal(250),
        "protein": Decimal(22),
        "carbs": Decimal("27.5"),
        "fat": None,
        "fibre_g": None,
        "sugar_g": None,
        "saturated_fat_g": None,
        "sodium_mg": None,
    }
    # Carbs are known for one portion of two: at least 27.5, not 27.5.
    assert totals.incomplete == {"carbs"}
    assert totals.estimated == frozenset()


def test_a_sum_is_an_estimate_when_any_value_in_it_is():
    totals = portion_totals(
        [
            _portion(marks={"calories"}, calories="180", fat="7"),
            _portion(marks={"fat"}, calories="110"),
        ]
    )
    # The second portion's fat mark names no value, so fat is not an estimate.
    assert totals.estimated == {"calories"}
    assert totals.incomplete == {"fat"}


def test_no_portions_know_nothing():
    totals = portion_totals([])
    assert set(totals.values.values()) == {None}
    assert totals.incomplete == frozenset()
