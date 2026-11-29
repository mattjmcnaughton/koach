"""The calorie calculations and adopting the target (T44, R2 TDD 5.1)."""

from datetime import date
from decimal import Decimal
from typing import TYPE_CHECKING
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from koach.domain.calories import MISSING_LINES, ActivityLevel, MissingInput, Sex
from koach.dtos.seasons import TargetOut

if TYPE_CHECKING:
    from koach.services.calorie_target import CalorieTargetView


class MissingOut(BaseModel):
    """An input the calculation needs and does not have (constitution 1.1)."""

    input: MissingInput
    # What You and the agent say, such as "A weight is needed".
    line: str


class CalorieInputsOut(BaseModel):
    """Each input, as of today, in metric; null where not known."""

    today: date
    birth_date: date | None
    age: int | None
    sex: Sex | None
    height_cm: Decimal | None
    activity_level: ActivityLevel | None
    activity_factor: Decimal | None
    # The latest weigh-in, kg, its date, and whether it is an estimate.
    weight_kg: Decimal | None
    weight_on: date | None
    weight_estimated: bool
    calorie_aim: int | None


class CalorieHabitOut(BaseModel):
    """A habit the target can be adopted into, with its target in force today."""

    habit_id: UUID
    title: str
    target: TargetOut | None


class CalorieTargetOut(BaseModel):
    """Maintenance calories and the suggested target, with every step.

    Resting energy (Mifflin–St Jeor) is 10 × weight_kg + 6.25 × height_cm −
    5 × age, + 5 for male or − 161 for female; maintenance is resting ×
    activity_factor rounded to the nearest 50 kcal, halves up; the target is
    maintenance + calorie_aim, rounded to 50 again. Each is null while
    `missing` names an input; the target is also null without a calorie aim.
    `estimated` (≈) when the weight read is an estimate.
    """

    inputs: CalorieInputsOut
    missing: list[MissingOut]
    resting_kcal: Decimal | None
    maintenance_exact_kcal: Decimal | None
    maintenance_kcal: int | None
    target_kcal: int | None
    estimated: bool
    # Where Adopt can set it: the current season's live day calorie habits.
    habits: list[CalorieHabitOut]


class AdoptIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    habit_id: UUID


class AdoptedOut(BaseModel):
    """The habit's target from today, and the calculation it came from."""

    target: TargetOut
    calorie_target: CalorieTargetOut


def _plain(value: Decimal | None) -> Decimal | None:
    """Without trailing zeros or an exponent: 1755.00 is 1755, 2720.250 is 2720.25."""
    if value is None:
        return None
    if value == value.to_integral_value():
        return value.quantize(Decimal(1))
    return value.normalize()


def calorie_target_out(view: "CalorieTargetView") -> CalorieTargetOut:
    calc = view.calculation
    given = calc.inputs
    return CalorieTargetOut(
        inputs=CalorieInputsOut(
            today=given.today,
            birth_date=given.birth_date,
            age=calc.age,
            sex=given.sex,
            height_cm=_plain(given.height_cm),
            activity_level=given.activity_level,
            activity_factor=calc.factor,
            weight_kg=_plain(given.weight_kg),
            weight_on=view.weight_on,
            weight_estimated=given.weight_estimated,
            calorie_aim=given.calorie_aim,
        ),
        missing=[
            MissingOut(input=name, line=MISSING_LINES[name]) for name in calc.missing
        ],
        resting_kcal=_plain(calc.resting),
        maintenance_exact_kcal=_plain(calc.maintenance_exact),
        maintenance_kcal=calc.maintenance,
        target_kcal=calc.target,
        estimated=calc.estimated,
        habits=[
            CalorieHabitOut(
                habit_id=h.habit.id,
                title=h.habit.title,
                target=None if h.target is None else TargetOut.model_validate(h.target),
            )
            for h in view.habits
        ],
    )
