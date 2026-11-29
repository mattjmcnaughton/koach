"""The calorie calculations, against TDD 5.1's table worked out by hand (D28)."""

from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest

from koach.domain.calories import CalorieInputs, age_on, calorie_target, nearest_50
from koach.domain.units import to_metric

TODAY = date(2026, 11, 29)


MALE = CalorieInputs(
    today=TODAY,
    birth_date=date(1991, 6, 15),
    sex="male",
    height_cm=Decimal(180),
    activity_level="moderately_active",
    calorie_aim=-500,
    weight_kg=Decimal(80),
)
FEMALE = CalorieInputs(
    today=TODAY,
    birth_date=date(1985, 11, 29),
    sex="female",
    height_cm=Decimal(165),
    activity_level="lightly_active",
    calorie_aim=-250,
    weight_kg=Decimal(62),
)


def _male(**changes) -> CalorieInputs:
    return replace(MALE, **changes)


def _female(**changes) -> CalorieInputs:
    return replace(FEMALE, **changes)


@pytest.mark.parametrize(
    ("inputs", "age", "resting", "exact", "maintenance", "target", "estimated"),
    [
        (_male(), 35, "1755", "2720.25", 2700, 2200, False),
        (_male(calorie_aim=-333), 35, "1755", "2720.25", 2700, 2350, False),
        (_male(calorie_aim=None), 35, "1755", "2720.25", 2700, None, False),
        # Born on this date: 41 today.
        (_female(), 41, "1285.25", "1767.21875", 1750, 1500, False),
        # Born a day later: still 40.
        (
            _female(birth_date=date(1985, 11, 30)),
            40,
            "1290.25",
            "1774.09375",
            1750,
            1500,
            False,
        ),
        (_male(weight_estimated=True), 35, "1755", "2720.25", 2700, 2200, True),
    ],
)
def test_the_tables_rows(inputs, age, resting, exact, maintenance, target, estimated):
    found = calorie_target(inputs)
    assert found.missing == ()
    assert found.age == age
    assert found.resting == Decimal(resting)
    assert found.maintenance_exact == Decimal(exact)
    assert found.maintenance == maintenance
    assert found.target == target
    assert found.estimated is estimated


def test_no_weigh_in_names_the_weight_and_guesses_nothing():
    found = calorie_target(_male(weight_kg=None))
    assert found.missing == ("weight",)
    assert (found.resting, found.maintenance, found.target) == (None, None, None)
    # Age and factor still show: they are known.
    assert (found.age, found.factor) == (35, Decimal("1.55"))


def test_no_sex_shows_no_estimate_and_no_averaged_formula():
    found = calorie_target(_female(sex=None, weight_kg=None))
    assert found.missing == ("weight", "sex")
    assert found.maintenance is None


def test_every_missing_input_is_named_in_order():
    found = calorie_target(
        CalorieInputs(TODAY, None, None, None, None, -500, None, weight_estimated=True)
    )
    assert found.missing == ("weight", "birth_date", "sex", "height", "activity_level")
    # An estimate mark needs something it marks.
    assert found.estimated is False


@pytest.mark.parametrize(
    ("value", "rounded"),
    [("2724.99", 2700), ("2725", 2750), ("2775", 2800), ("24.99", 0)],
)
def test_rounding_to_50_halves_up(value, rounded):
    assert nearest_50(Decimal(value)) == rounded


def test_a_leap_day_birthday_turns_a_year_on_1_march():
    born = date(2000, 2, 29)
    assert age_on(born, date(2027, 2, 28)) == 26
    assert age_on(born, date(2027, 3, 1)) == 27


def test_five_foot_eleven_is_180_34_cm_exactly():
    assert to_metric(Decimal(5 * 12 + 11), "in") == Decimal("180.34")
