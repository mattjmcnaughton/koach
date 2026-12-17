"""Meal, drink and usual meal DTOs (T12, D9).

No write DTO has a source field (constitution 1.4), and `extra="forbid"` refuses
one sent anyway. Calories are kcal and protein, carbs and fat grams, as decimal
strings; fibre, sugar and saturated fat are grams and sodium milligrams, named
with their unit (`fibre_g`, `sodium_mg`, FOOD-2). A drink's amount goes in with
its unit (`ml` or `fl_oz`) and comes out in millilitres. Every value is
optional; `null` means unknown, never 0 (1.1).

An edit sets only the fields it sends. A portion list in an edit is the whole
list: each portion names its `id`, a new `id` adds one, an existing one sets the
fields sent, and a portion left out is removed.
"""

from collections.abc import Sequence
from datetime import date, time
from decimal import Decimal
from typing import TYPE_CHECKING, Annotated, Any, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from koach.domain.food import NUTRIENTS, portion_totals
from koach.models.food import (
    Drink,
    FoodLabel,
    Meal,
    Portion,
    UsualMeal,
    UsualMealPortion,
    VolumeUnit,
)

Amount = Annotated[
    Decimal, Field(ge=0, max_digits=12, decimal_places=4, allow_inf_nan=False)
]
Food = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
]
Words = Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]

if TYPE_CHECKING:
    from koach.services.food import UsualMeals


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Nutrients(_In):
    """Calories in kcal; sodium in mg; the others in grams."""

    calories: Amount | None = None
    protein: Amount | None = None
    carbs: Amount | None = None
    fat: Amount | None = None
    fibre_g: Amount | None = None
    sugar_g: Amount | None = None
    saturated_fat_g: Amount | None = None
    sodium_mg: Amount | None = None

    def given(self) -> dict[str, Decimal | None]:
        """The nutrients sent, `null` ones included."""
        return {name: getattr(self, name) for name in self.model_fields_set}


class PortionIn(Nutrients):
    food: Food
    amount: Words | None = None
    labels: list[FoodLabel] = Field(default_factory=list, max_length=5)

    def values(self) -> dict[str, Any]:
        return self.model_dump()


class PortionEdit(Nutrients):
    """A portion of an edited list: a new `id` adds it, a known one sets what's sent."""

    id: UUID
    food: Food | None = None
    amount: Words | None = None
    labels: list[FoodLabel] | None = Field(default=None, max_length=5)

    @model_validator(mode="after")
    def _never_absent(self) -> Self:
        for name in ("food", "labels"):
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"a portion's {name} is never null")
        return self

    def values(self) -> dict[str, Any]:
        return {name: getattr(self, name) for name in self.model_fields_set - {"id"}}


Portions = Annotated[list[PortionIn], Field(max_length=50)]
PortionEdits = Annotated[list[PortionEdit], Field(max_length=50)]


class MealIn(_In):
    """Record a meal: portions, totals only, or a usual meal's portions.

    Only `id` and `local_date` are needed.
    """

    id: UUID
    local_date: date
    local_time: time | None = None
    description: Description | None = None
    totals: Nutrients | None = None
    portions: Portions = Field(default_factory=list)
    usual_meal_id: UUID | None = None


class MealEdit(_In):
    local_date: date | None = None
    local_time: time | None = None
    description: Description | None = None
    totals: Nutrients | None = None
    portions: PortionEdits | None = None

    @model_validator(mode="after")
    def _never_absent(self) -> Self:
        for name in ("local_date", "totals", "portions"):
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"{name} is never null; leave it out to keep it")
        return self


class VolumeIn(_In):
    """An amount with its unit, such as `{"value": "12", "unit": "fl_oz"}`."""

    value: Amount
    unit: VolumeUnit


class DrinkIn(_In):
    """Record a drink. Only `id` and `local_date` are needed."""

    id: UUID
    local_date: date
    local_time: time | None = None
    what: Words | None = None
    volume: VolumeIn | None = None
    calories: Amount | None = None


class DrinkEdit(_In):
    local_date: date | None = None
    local_time: time | None = None
    what: Words | None = None
    volume: VolumeIn | None = None
    calories: Amount | None = None

    @model_validator(mode="after")
    def _date_is_never_absent(self) -> Self:
        if "local_date" in self.model_fields_set and self.local_date is None:
            raise ValueError("an entry always has a date")
        return self


Name = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
]
WordList = Annotated[
    list[Annotated[str, StringConstraints(strip_whitespace=True, max_length=60)]],
    Field(max_length=20),
]


class UsualMealIn(_In):
    """Save a usual meal from portions, or from a recorded meal (`from_meal_id`)."""

    id: UUID
    name: Name
    words: WordList = Field(default_factory=list)
    portions: Portions = Field(default_factory=list)
    from_meal_id: UUID | None = None


class UsualMealOffers(BaseModel):
    """How Koach offers usual meals: the weeks after the person says Yes or
    Not now to one before it offers the same foods again; null is never."""

    model_config = ConfigDict(extra="forbid")

    back_off_weeks: int | None = Field(ge=1, le=104)


class UsualMealEdit(_In):
    name: Name | None = None
    words: WordList | None = None
    portions: PortionEdits | None = None

    @model_validator(mode="after")
    def _never_absent(self) -> Self:
        for name in ("name", "words", "portions"):
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"{name} is never null; leave it out to keep it")
        return self


class PortionOut(BaseModel):
    id: UUID
    food: str
    amount: str | None
    calories: Decimal | None
    protein: Decimal | None
    carbs: Decimal | None
    fat: Decimal | None
    fibre_g: Decimal | None
    sugar_g: Decimal | None
    saturated_fat_g: Decimal | None
    sodium_mg: Decimal | None
    labels: list[FoodLabel]
    estimated: list[str]

    @classmethod
    def of(cls, portion: Portion | UsualMealPortion) -> Self:
        return cls(
            id=portion.id,
            food=portion.food,
            amount=portion.amount,
            **{name: getattr(portion, name) for name in NUTRIENTS},
            labels=list(portion.labels),  # ty: ignore[invalid-argument-type]
            estimated=list(portion.estimated),
        )


class TotalsOut(BaseModel):
    """Totals in kcal and grams; `incomplete` names sums with an unknown part."""

    calories: Decimal | None
    protein: Decimal | None
    carbs: Decimal | None
    fat: Decimal | None
    fibre_g: Decimal | None
    sugar_g: Decimal | None
    saturated_fat_g: Decimal | None
    sodium_mg: Decimal | None
    estimated: list[str]
    incomplete: list[str]

    @classmethod
    def of_portions(cls, portions: Sequence[Portion | UsualMealPortion]) -> Self:
        totals = portion_totals(
            [({n: getattr(p, n) for n in NUTRIENTS}, p.estimated) for p in portions]
        )
        return cls(
            **totals.values,
            estimated=sorted(totals.estimated),
            incomplete=sorted(totals.incomplete),
        )


class MealOut(BaseModel):
    """A meal's values. `totals` add up its portions, or are its own without any."""

    description: str | None
    usual_meal_id: UUID | None
    portions: list[PortionOut]
    totals: TotalsOut

    @classmethod
    def of(cls, meal: Meal, portions: Sequence[Portion]) -> Self:
        totals = (
            TotalsOut.of_portions(portions)
            if portions
            else TotalsOut(
                **{n: getattr(meal, n) for n in NUTRIENTS},
                estimated=sorted(meal.estimated),
                incomplete=[],
            )
        )
        return cls(
            description=meal.description,
            usual_meal_id=meal.usual_meal_id,
            portions=[PortionOut.of(p) for p in portions],
            totals=totals,
        )


class DrinkOut(BaseModel):
    what: str | None
    volume_ml: Decimal | None
    calories: Decimal | None
    estimated: list[str]

    @classmethod
    def of(cls, drink: Drink) -> Self:
        return cls(
            what=drink.what,
            volume_ml=drink.volume_ml,
            calories=drink.calories,
            estimated=list(drink.estimated),
        )


class UsualMealOut(BaseModel):
    id: UUID
    name: str
    words: list[str]
    portions: list[PortionOut]
    totals: TotalsOut

    @classmethod
    def of(cls, usual: UsualMeal, portions: Sequence[UsualMealPortion]) -> Self:
        return cls(
            id=usual.id,
            name=usual.name,
            words=list(usual.words),
            portions=[PortionOut.of(p) for p in portions],
            totals=TotalsOut.of_portions(portions),
        )


class UsualMealsOut(BaseModel):
    usual_meals: list[UsualMealOut]
    # The usual meal recorded most often before 11:00, which Today's usual
    # breakfast chip records; null with none recorded before 11:00 (UI-10).
    usual_breakfast_id: UUID | None

    @classmethod
    def of(cls, saved: "UsualMeals") -> Self:
        return cls(
            usual_meals=[
                UsualMealOut.of(s.usual_meal, s.portions) for s in saved.usual_meals
            ],
            usual_breakfast_id=saved.usual_breakfast_id,
        )
