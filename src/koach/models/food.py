"""Meals, portions, drinks and usual meals, as entry children (ADR 0006, TDD 5.4).

A meal and a drink are children of `entries`, keyed by the entry's ID, and
repeat its User and date through a foreign key that follows the entry, as a
measurement does. A meal holds either portions or totals (FOOD-1): with
portions its calories and nutrients add up from them, and its own totals stay
absent. A usual meal holds the portions a meal recorded from it copies, with
their estimate marks (D5).

Calories are in kcal; protein, carbs, fat, fibre, sugar and saturated fat in
grams; sodium in milligrams (FOOD-2); a drink's volume is in millilitres
(constitution 6.2). Every value is absent when not known (1.1).
"""

from datetime import date
from decimal import Decimal
from typing import Literal
from uuid import UUID

from sqlalchemy import ARRAY, Date, ForeignKeyConstraint, Integer, Numeric, Text
from sqlalchemy.orm import Mapped, mapped_column

from koach.db import Base
from koach.domain.food import NUTRIENTS
from koach.models.base import UserOwned

VolumeUnit = Literal["ml", "fl_oz"]
FoodLabel = Literal["vegetable", "fruit", "whole_grain", "legume", "ultra_processed"]

# The columns of each table that can be estimates (D10).
MEAL_ESTIMABLE: tuple[str, ...] = NUTRIENTS
PORTION_ESTIMABLE: tuple[str, ...] = ("amount", *NUTRIENTS)
DRINK_ESTIMABLE: tuple[str, ...] = ("volume_ml", "calories")


class _Nutrients:
    calories: Mapped[Decimal | None] = mapped_column(Numeric)
    protein: Mapped[Decimal | None] = mapped_column(Numeric)
    carbs: Mapped[Decimal | None] = mapped_column(Numeric)
    fat: Mapped[Decimal | None] = mapped_column(Numeric)
    fibre_g: Mapped[Decimal | None] = mapped_column(Numeric)
    sugar_g: Mapped[Decimal | None] = mapped_column(Numeric)
    saturated_fat_g: Mapped[Decimal | None] = mapped_column(Numeric)
    sodium_mg: Mapped[Decimal | None] = mapped_column(Numeric)


class _PortionColumns(_Nutrients):
    position: Mapped[int] = mapped_column(Integer)
    food: Mapped[str] = mapped_column(Text)
    amount: Mapped[str | None] = mapped_column(Text)
    labels: Mapped[list[str]] = mapped_column(ARRAY(Text))
    estimated: Mapped[list[str]] = mapped_column(ARRAY(Text))


def _follows_entry() -> ForeignKeyConstraint:
    return ForeignKeyConstraint(
        ["id", "user_id", "local_date"],
        ["entries.id", "entries.user_id", "entries.local_date"],
        ondelete="CASCADE",
        onupdate="CASCADE",
    )


class UsualMeal(UserOwned, Base):
    """A meal the person eats repeatedly; `words` identify it (FOOD-3, AGT-7)."""

    __tablename__ = "usual_meals"

    __table_args__ = (
        ForeignKeyConstraint(
            ["from_meal_id", "user_id"], ["meals.id", "meals.user_id"]
        ),
    )

    name: Mapped[str] = mapped_column(Text)
    # Arrays without a server default here, so a repeated create compares them.
    words: Mapped[list[str]] = mapped_column(ARRAY(Text))
    # The meal it was saved from, if any, so a repeat with another is a conflict.
    from_meal_id: Mapped[UUID | None] = mapped_column()


class Meal(_Nutrients, UserOwned, Base):
    """A meal's values. The nutrient columns hold totals for a meal without portions."""

    __tablename__ = "meals"
    __table_args__ = (
        _follows_entry(),
        ForeignKeyConstraint(
            ["usual_meal_id", "user_id"], ["usual_meals.id", "usual_meals.user_id"]
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    local_date: Mapped[date] = mapped_column(Date)
    description: Mapped[str | None] = mapped_column(Text)
    usual_meal_id: Mapped[UUID | None] = mapped_column()
    estimated: Mapped[list[str]] = mapped_column(ARRAY(Text))


class Portion(_PortionColumns, UserOwned, Base):
    """One food within a meal (FOOD-2)."""

    __tablename__ = "portions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["meal_id", "user_id"], ["meals.id", "meals.user_id"], ondelete="CASCADE"
        ),
    )

    meal_id: Mapped[UUID] = mapped_column()


class UsualMealPortion(_PortionColumns, UserOwned, Base):
    """One food within a usual meal, copied onto each meal recorded from it."""

    __tablename__ = "usual_meal_portions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["usual_meal_id", "user_id"],
            ["usual_meals.id", "usual_meals.user_id"],
            ondelete="CASCADE",
        ),
    )

    usual_meal_id: Mapped[UUID] = mapped_column()


class Drink(UserOwned, Base):
    """What was drunk, and optionally how much and its calories (FOOD-5)."""

    __tablename__ = "drinks"
    __table_args__ = (_follows_entry(),)

    id: Mapped[UUID] = mapped_column(primary_key=True)
    local_date: Mapped[date] = mapped_column(Date)
    what: Mapped[str | None] = mapped_column(Text)
    volume_ml: Mapped[Decimal | None] = mapped_column(Numeric)
    calories: Mapped[Decimal | None] = mapped_column(Numeric)
    estimated: Mapped[list[str]] = mapped_column(ARRAY(Text))
