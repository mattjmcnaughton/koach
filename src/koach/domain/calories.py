"""Maintenance calories and the suggested calorie target (D28, ACC-5, TDD 5.1).

Pure, with no database (constitution 3.2). Both are worked out on read and
never stored (constitution 1.6):

1. age is whole years on today's local date;
2. body weight is the latest weigh-in, in kg, marked ≈ when it is an estimate;
3. resting energy (Mifflin–St Jeor) is 10 × kg + 6.25 × cm − 5 × age, plus 5
   for male or minus 161 for female;
4. maintenance calories are resting energy × the activity level's factor,
   rounded to the nearest 50 kcal, halves up;
5. with a calorie aim, the target is the rounded maintenance plus the aim,
   rounded to the nearest 50 kcal again, so the shown sum adds up.

A missing input is named, never guessed (constitution 1.1): no averaged
formula stands in for a missing sex. Calories burned in training are never
added back. The levels, factors and sexes are the R2 defaults (Q3, Q4),
awaiting Matt.
"""

from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

Sex = Literal["female", "male"]
ActivityLevel = Literal[
    "sedentary", "lightly_active", "moderately_active", "very_active", "extra_active"
]
MissingInput = Literal["weight", "birth_date", "sex", "height", "activity_level"]

FACTORS: dict[ActivityLevel, Decimal] = {
    "sedentary": Decimal("1.2"),
    "lightly_active": Decimal("1.375"),
    "moderately_active": Decimal("1.55"),
    "very_active": Decimal("1.725"),
    "extra_active": Decimal("1.9"),
}
_SEX_CONSTANT: dict[Sex, Decimal] = {"male": Decimal(5), "female": Decimal(-161)}

# What each missing input reads, in You and for the agent.
MISSING_LINES: dict[MissingInput, str] = {
    "weight": "A weight is needed",
    "birth_date": "A birth date is needed for this estimate",
    "sex": "Sex is needed for this estimate",
    "height": "A height is needed for this estimate",
    "activity_level": "An activity level is needed for this estimate",
}

STEP = Decimal(50)


def nearest_50(value: Decimal) -> int:
    """`value` rounded to the nearest 50, halves up: 2,725 is 2,750."""
    return int((value / STEP).quantize(Decimal(1), rounding=ROUND_HALF_UP) * STEP)


def age_on(birth_date: date, today: date) -> int:
    """Whole years on `today`: the birthday itself counts."""
    before_birthday = (today.month, today.day) < (birth_date.month, birth_date.day)
    return today.year - birth_date.year - before_birthday


@dataclass(frozen=True)
class CalorieInputs:
    """The profile's inputs and the latest weigh-in; None where not known."""

    today: date
    birth_date: date | None
    sex: Sex | None
    height_cm: Decimal | None
    activity_level: ActivityLevel | None
    calorie_aim: int | None
    weight_kg: Decimal | None
    weight_estimated: bool = False


@dataclass(frozen=True)
class CalorieTarget:
    """Each step of the calculation, or what is missing for it."""

    inputs: CalorieInputs
    missing: tuple[MissingInput, ...]
    age: int | None
    factor: Decimal | None
    # Absent when an input is missing.
    resting: Decimal | None
    maintenance_exact: Decimal | None
    maintenance: int | None
    # Absent also without a calorie aim: then only maintenance shows.
    target: int | None
    # ≈: the weight it reads is an estimate (constitution 1.5).
    estimated: bool


def calorie_target(inputs: CalorieInputs) -> CalorieTarget:
    missing: list[MissingInput] = []
    if inputs.weight_kg is None:
        missing.append("weight")
    if inputs.birth_date is None:
        missing.append("birth_date")
    if inputs.sex is None:
        missing.append("sex")
    if inputs.height_cm is None:
        missing.append("height")
    if inputs.activity_level is None:
        missing.append("activity_level")
    age = None if inputs.birth_date is None else age_on(inputs.birth_date, inputs.today)
    factor = None if inputs.activity_level is None else FACTORS[inputs.activity_level]
    resting = maintenance_exact = maintenance = target = None
    if not missing:
        assert inputs.weight_kg is not None and inputs.height_cm is not None
        assert age is not None and inputs.sex is not None and factor is not None
        resting = (
            10 * inputs.weight_kg
            + Decimal("6.25") * inputs.height_cm
            - 5 * age
            + _SEX_CONSTANT[inputs.sex]
        )
        maintenance_exact = resting * factor
        maintenance = nearest_50(maintenance_exact)
        if inputs.calorie_aim is not None:
            target = nearest_50(Decimal(maintenance + inputs.calorie_aim))
    return CalorieTarget(
        inputs=inputs,
        missing=tuple(missing),
        age=age,
        factor=factor,
        resting=resting,
        maintenance_exact=maintenance_exact,
        maintenance=maintenance,
        target=target,
        estimated=inputs.weight_estimated and maintenance is not None,
    )
