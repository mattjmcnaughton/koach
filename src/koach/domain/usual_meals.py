"""Recurring meals: which logged meals the person keeps eating (pure).

The weekly usual meal run (services/usual_meal_runs.py) groups the last
`WINDOW_DAYS` of meals by their foods, with no model involved:

- A meal's **foods** are its portions' food names, each lower-cased, without
  punctuation and with a plain plural `s` dropped, as a set. Amounts don't
  count: "oats 60 g" and "oats 70 g" are the same food.
- Two sets of foods are **similar** when they share at least `SIMILAR` of
  their foods together (Jaccard), so one food added or swapped in a meal of
  four or more still matches, and a different meal does not.
- Meals group around the most eaten set of foods first; a set joins the first
  group whose set it is similar to. A group eaten at least `MIN_TIMES` times
  is **recurring**. Time of day never splits a group (Matt, 17 Dec 2026); it
  only words the explanation, such as "usually before 11:00".
"""

import re
from collections import Counter, defaultdict
from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass
from datetime import date, time
from uuid import UUID

WINDOW_DAYS = 42
MIN_TIMES = 4
SIMILAR = 0.75
# The most usual meals one weekly run offers, most eaten first.
MAX_OFFERS = 3

_NOT_WORD = re.compile(r"[^\w]+")

# Times of day the explanation can name: (from, to, words), to exclusive.
_SPANS: tuple[tuple[time, time, str], ...] = (
    (time(0), time(11), "before 11:00"),
    (time(11), time(15), "between 11:00 and 15:00"),
    (time(15), time(18), "between 15:00 and 18:00"),
    (time(18), time.max, "after 18:00"),
)


def food_key(name: str) -> str:
    """One food name as the grouping compares it."""
    words = _NOT_WORD.sub(" ", name.lower()).split()
    return " ".join(
        w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w
        for w in words
    )


def foods_of(names: Iterable[str]) -> frozenset[str]:
    return frozenset(k for k in map(food_key, names) if k)


def similar(a: Collection[str], b: Collection[str]) -> bool:
    a, b = set(a), set(b)
    if not a or not b:
        return False
    return len(a & b) / len(a | b) >= SIMILAR


@dataclass(frozen=True)
class LoggedMeal:
    id: UUID
    local_date: date
    local_time: time | None
    foods: frozenset[str]


@dataclass(frozen=True)
class Recurring:
    """A group of meals eaten at least `MIN_TIMES` times."""

    # The group's most eaten set of foods, sorted.
    foods: tuple[str, ...]
    # Its latest meal with exactly those foods: the portions to offer.
    meal_id: UUID
    times: int


def _latest(meals: Sequence[LoggedMeal]) -> LoggedMeal:
    return max(meals, key=lambda m: (m.local_date, m.local_time or time.min, m.id))


def explanation(meals: Sequence[LoggedMeal]) -> str:
    """Why a group is offered, such as "Eaten 9 times in 6 weeks, usually
    before 11:00": the usual time only when two thirds of its timed meals
    fall in one span."""
    weeks = WINDOW_DAYS // 7
    usually = _usually(meals)
    return f"Eaten {len(meals)} times in {weeks} weeks" + (
        f", usually {usually}." if usually else "."
    )


def _usually(meals: Sequence[LoggedMeal]) -> str | None:
    timed = [m.local_time for m in meals if m.local_time is not None]
    if len(timed) < 2:
        return None
    counts = Counter(
        words for t in timed for start, end, words in _SPANS if start <= t < end
    )
    words, count = counts.most_common(1)[0]
    return words if count * 3 >= len(timed) * 2 else None


def recurring(meals: Sequence[LoggedMeal]) -> list[Recurring]:
    """The recurring groups among `meals`, most eaten first."""
    by_foods: dict[frozenset[str], list[LoggedMeal]] = defaultdict(list)
    for meal in meals:
        if meal.foods:
            by_foods[meal.foods].append(meal)
    # Most eaten first, then most recent, then by name, so the result is stable.
    order = sorted(
        by_foods,
        key=lambda f: (
            -len(by_foods[f]),
            -_latest(by_foods[f]).local_date.toordinal(),
            sorted(f),
        ),
    )
    groups: list[tuple[frozenset[str], list[LoggedMeal]]] = []
    for foods in order:
        for anchor, members in groups:
            if similar(foods, anchor):
                members.extend(by_foods[foods])
                break
        else:
            groups.append((foods, list(by_foods[foods])))
    found = [
        Recurring(
            foods=tuple(sorted(anchor)),
            meal_id=_latest(by_foods[anchor]).id,
            times=len(members),
        )
        for anchor, members in groups
        if len(members) >= MIN_TIMES
    ]
    return sorted(found, key=lambda r: -r.times)


def matching(meals: Sequence[LoggedMeal], foods: Collection[str]) -> list[LoggedMeal]:
    """The meals similar to `foods`, as a run counts them when it offers."""
    return [m for m in meals if similar(m.foods, foods)]
