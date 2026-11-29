"""A meal's calories and nutrients, added up from its portions (FOOD-1, 7.1).

Unknown is never zero (constitution 1.1): a nutrient no portion records stays
absent, and one only some portions record is their known sum, marked
incomplete, which the app shows with a trailing plus, such as "650+ kcal". The
sum is an estimate when any value in it is one (1.5).
"""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal, get_args

# Calories in kcal; protein, carbs, fat, fibre, sugar and saturated fat in
# grams; sodium in milligrams (FOOD-2). The names are the columns.
Nutrient = Literal[
    "calories",
    "protein",
    "carbs",
    "fat",
    "fibre_g",
    "sugar_g",
    "saturated_fat_g",
    "sodium_mg",
]
NUTRIENTS: tuple[str, ...] = get_args(Nutrient)


@dataclass(frozen=True)
class Totals:
    """Each nutrient's total, or None; which are estimates or incomplete."""

    values: Mapping[str, Decimal | None]
    estimated: frozenset[str]
    incomplete: frozenset[str]


def portion_totals(
    portions: Sequence[tuple[Mapping[str, Decimal | None], Collection[str]]],
) -> Totals:
    """The totals of `portions`, each its nutrient values and its estimated columns."""
    values: dict[str, Decimal | None] = {}
    estimated: set[str] = set()
    incomplete: set[str] = set()
    for nutrient in NUTRIENTS:
        known: list[tuple[Decimal, Collection[str]]] = []
        for nutrients, marks in portions:
            value = nutrients.get(nutrient)
            if value is not None:
                known.append((value, marks))
        values[nutrient] = (
            sum((value for value, _ in known), Decimal(0)) if known else None
        )
        if known and len(known) < len(portions):
            incomplete.add(nutrient)
        if any(nutrient in marks for _, marks in known):
            estimated.add(nutrient)
    return Totals(values, frozenset(estimated), frozenset(incomplete))
