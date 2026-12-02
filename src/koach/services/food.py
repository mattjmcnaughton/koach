"""Meals, portions, drinks and usual meals (T12, FOOD-1 to FOOD-5, D5, TDD 5.4).

Every write is one transaction through `unit_of_work`, with its source taken
from the actor (constitution 1.4). A meal or a drink needs only its date (1.8);
every value is optional and absent means unknown (1.1).

- **Meals (FOOD-1, FOOD-2).** A meal holds portions or totals, never both: with
  portions, its calories and nutrients add up from them (`domain.food`), so its
  own totals stay absent.
- **Usual meals (FOOD-3, FOOD-4, D5).** Recording a meal from a usual meal
  copies the usual meal's portions and their estimate marks onto the new meal,
  so neither the caller nor an agent can alter them on the way. Saving a meal as
  a usual meal copies its portions and marks the same way. A copy is a copy:
  editing a usual meal never changes a meal recorded from it, and editing that
  meal never changes the usual meal.
- **Estimate marks** follow `domain.estimates`: the person's edit clears the
  marks of what it sets, and an agent's never clears one.

Repeat-safe (constitution 3.4): creates take a client-chosen ID, and a meal's or
usual meal's portions take IDs derived from it, so repeating a create returns
the original and different input is a conflict. An edit's portion list names
each portion by ID: a new ID adds one, an existing ID sets the fields given, and
a portion left out is removed, so repeating the edit changes nothing.

Agents (constitution 4.1, ADR 0008): an agent may record, edit and delete any
meal or drink, the person's too, and save, edit and remove usual meals, as the
agent mode allows; the catalog's write wrapper enforces the mode.
"""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, time
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid5

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from koach.domain.estimates import marks_after
from koach.domain.units import to_metric
from koach.errors import AppError, ErrorDetail, NotFoundError
from koach.models.food import (
    DRINK_ESTIMABLE,
    MEAL_ESTIMABLE,
    NUTRIENTS,
    PORTION_ESTIMABLE,
    Portion,
    UsualMeal,
    UsualMealPortion,
    VolumeUnit,
)
from koach.repositories.base import ConflictError
from koach.repositories.entries import EntryRepository
from koach.repositories.food import (
    DrinkRepository,
    MealRepository,
    PortionRepository,
    UsualMealPortionRepository,
    UsualMealRepository,
)
from koach.services.entries import (
    KEEP,
    RecordedEntry,
    _Keep,
    recorded_entries,
)
from koach.services.unit_of_work import Actor, unit_of_work

# What a portion holds besides its marks; `food` is the one it can't be without.
PORTION_FIELDS: frozenset[str] = frozenset({"food", "amount", "labels", *NUTRIENTS})


@dataclass(frozen=True)
class Volume:
    """A drink's amount as given, such as 12 fl_oz."""

    value: Decimal
    unit: VolumeUnit


@dataclass(frozen=True)
class PortionChange:
    """A portion to write: `values` holds the fields it sets.

    `estimated` names the values an agent estimated; a person's are never
    marked.
    """

    id: UUID
    values: Mapping[str, Any]
    estimated: Collection[str] = ()


@dataclass(frozen=True)
class RecordedUsualMeal:
    usual_meal: UsualMeal
    portions: list[UsualMealPortion] = field(default_factory=list)


# Meals timed before this are breakfasts, for the usual breakfast (UI-10).
BREAKFAST_BEFORE = time(11)


@dataclass(frozen=True)
class UsualMeals:
    usual_meals: list[RecordedUsualMeal]
    # The usual meal recorded most often before 11:00; None with none recorded
    # then (UI-10).
    usual_breakfast_id: UUID | None


class InvalidFoodError(AppError):
    """Input the food rules refuse, named by field only (U19)."""

    status_code = 422
    code = "validation_failed"

    def __init__(self, field_name: str, problem: str) -> None:
        super().__init__(
            "The request is not valid.",
            [ErrorDetail(field=field_name, problem=problem)],
        )


class NotAMealError(AppError):
    status_code = 409
    code = "not_a_meal"

    def __init__(self) -> None:
        super().__init__("This entry is not a meal.")


class NotADrinkError(AppError):
    status_code = 409
    code = "not_a_drink"

    def __init__(self) -> None:
        super().__init__("This entry is not a drink.")


def _checked(marks: Collection[str], allowed: Collection[str]) -> Collection[str]:
    unknown = set(marks) - set(allowed)
    if unknown:
        raise ValueError(f"not an estimable column: {sorted(unknown)}")
    return marks


def _by_person(actor: Actor) -> bool:
    return actor.source == "person"


def _portion_id(parent_id: UUID, position: int) -> UUID:
    """A portion's ID within the meal or usual meal its create made."""
    return uuid5(parent_id, f"portion:{position}")


def _new_portions(
    parent_id: UUID,
    portions: Sequence[Mapping[str, Any]],
    estimated: Sequence[Collection[str]],
) -> list[PortionChange]:
    return [
        PortionChange(_portion_id(parent_id, position), values, marks)
        for position, (values, marks) in enumerate(
            zip(portions, estimated, strict=True)
        )
    ]


async def _set_portions(
    repository: PortionRepository | UsualMealPortionRepository,
    parent: Mapping[str, UUID],
    current: Sequence[Portion | UsualMealPortion],
    changes: Sequence[PortionChange],
    *,
    by_person: bool,
) -> list[Any]:
    """Make `changes` the portion list: add new IDs, set given fields, drop the rest."""
    live = {portion.id: portion for portion in current}
    if len({change.id for change in changes}) < len(changes):
        raise InvalidFoodError("portions", "each portion appears once")
    wanted = {change.id for change in changes}
    for portion in current:
        if portion.id not in wanted:
            await repository.soft_delete(portion.id)
    written_rows = []
    for position, change in enumerate(changes):
        unknown = set(change.values) - PORTION_FIELDS
        if unknown:
            raise ValueError(f"not a portion field: {sorted(unknown)}")
        _checked(change.estimated, PORTION_ESTIMABLE)
        values = dict(change.values)
        if "labels" in values:
            values["labels"] = sorted(set(values["labels"]))
        existing = live.get(change.id)
        if existing is None and not values.get("food"):
            raise InvalidFoodError("portions", "a portion needs its food")
        if existing is not None and "food" in values and not values["food"]:
            raise InvalidFoodError("portions", "a portion needs its food")
        marks = marks_after(
            existing.estimated if existing is not None else (),
            {name: values[name] for name in PORTION_ESTIMABLE if name in values},
            change.estimated,
            by_person=by_person,
        )
        if existing is None:
            row = await repository.create(
                change.id,
                **parent,
                position=position,
                food=values["food"],
                amount=values.get("amount"),
                **{name: values.get(name) for name in NUTRIENTS},
                labels=values.get("labels", []),
                estimated=sorted(marks),
            )
        else:
            if set(marks) != set(existing.estimated):
                values["estimated"] = sorted(marks)
            row = await repository.update(change.id, position=position, **values)
        written_rows.append(row)
    return written_rows


def _same_count(stored: Sequence[object], given: Sequence[object]) -> None:
    """A repeated create gives the portion list it gave first (constitution 3.4).

    Each portion's values are compared by its own create; this catches a
    portion added or left out.
    """
    if len(stored) != len(given):
        raise ConflictError("a repeat with a different portion list")


async def _copy_portions(
    repository: PortionRepository | UsualMealPortionRepository,
    parent: Mapping[str, UUID],
    parent_id: UUID,
    source: Sequence[Portion | UsualMealPortion],
) -> list[Any]:
    """Copy portions with their marks (D5); a repeat returns the earlier copies."""
    return [
        await repository.create(
            _portion_id(parent_id, position),
            **parent,
            position=position,
            food=portion.food,
            amount=portion.amount,
            **{name: getattr(portion, name) for name in NUTRIENTS},
            labels=list(portion.labels),
            estimated=list(portion.estimated),
        )
        for position, portion in enumerate(source)
    ]


def _totals(totals: Mapping[str, Decimal | None]) -> dict[str, Decimal | None]:
    unknown = set(totals) - set(NUTRIENTS)
    if unknown:
        raise ValueError(f"not a nutrient: {sorted(unknown)}")
    return dict(totals)


def _portions_or_totals(has_portions: bool, totals: Mapping[str, object]) -> None:
    if has_portions and any(value is not None for value in totals.values()):
        raise InvalidFoodError(
            "totals", "a meal with portions adds up its totals from them"
        )


async def record_meal(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    *,
    entry_id: UUID,
    local_date: date,
    local_time: time | None = None,
    description: str | None = None,
    totals: Mapping[str, Decimal | None] | None = None,
    totals_estimated: Collection[str] = (),
    portions: Sequence[Mapping[str, Any]] = (),
    portions_estimated: Sequence[Collection[str]] | None = None,
    usual_meal_id: UUID | None = None,
) -> RecordedEntry:
    """Record a meal with portions, with totals only, or from a usual meal.

    `portions` holds each portion's fields and `portions_estimated` the values
    an agent estimated in each. From a usual meal, its portions and their
    marks are copied, and no portions or totals may be given.
    """
    given_totals = _totals(totals or {})
    _checked(totals_estimated, MEAL_ESTIMABLE)
    marks_given = portions_estimated or [()] * len(portions)
    if usual_meal_id is not None and (
        portions or any(value is not None for value in given_totals.values())
    ):
        raise InvalidFoodError(
            "usual_meal_id", "a usual meal is recorded with its own portions"
        )
    _portions_or_totals(bool(portions), given_totals)
    marks = marks_after((), given_totals, totals_estimated, by_person=_by_person(actor))
    async with unit_of_work(actor, sessions) as session:
        entries = EntryRepository(session, actor.user_id)
        portion_rows = PortionRepository(session, actor.user_id)
        repeat = await entries.recorded(entry_id)
        source: list[UsualMealPortion] = []
        if usual_meal_id is not None and not repeat:
            usual_meals = UsualMealRepository(session, actor.user_id)
            if await usual_meals.get(usual_meal_id) is None:
                raise NotFoundError("No such usual meal.")
            found = await UsualMealPortionRepository(
                session, actor.user_id
            ).for_usual_meals([usual_meal_id])
            source = found[usual_meal_id]
        entry = await entries.create(
            entry_id,
            kind="meal",
            local_date=local_date,
            local_time=local_time,
            source=actor.source,
            agent_id=actor.agent_id,
        )
        meal = await MealRepository(session, actor.user_id).create(
            entry_id,
            local_date=local_date,
            description=description,
            usual_meal_id=usual_meal_id,
            **{name: given_totals.get(name) for name in NUTRIENTS},
            estimated=sorted(marks),
        )
        parent = {"meal_id": entry_id}
        if usual_meal_id is None:
            if repeat:
                _same_count(
                    (await portion_rows.for_meals([entry_id]))[entry_id], portions
                )
            written = await _set_portions(
                portion_rows,
                parent,
                [],
                _new_portions(entry_id, portions, marks_given),
                by_person=_by_person(actor),
            )
        elif not repeat:
            written = await _copy_portions(portion_rows, parent, entry_id, source)
        else:
            written = (await portion_rows.for_meals([entry_id]))[entry_id]
    return RecordedEntry(entry, None, meal, written)


async def edit_meal(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    entry_id: UUID,
    *,
    local_date: date | _Keep = KEEP,
    local_time: time | None | _Keep = KEEP,
    description: str | None | _Keep = KEEP,
    totals: Mapping[str, Decimal | None] | None = None,
    totals_estimated: Collection[str] = (),
    portions: Sequence[PortionChange] | _Keep = KEEP,
) -> RecordedEntry:
    """Set a meal's date, time, description, totals or portion list.

    `totals` holds the totals to set (None clears one). `portions`, when
    given, becomes the whole list: see `PortionChange`.
    """
    written_totals = _totals(totals or {})
    _checked(totals_estimated, MEAL_ESTIMABLE)
    by_person = _by_person(actor)
    async with unit_of_work(actor, sessions) as session:
        entries = EntryRepository(session, actor.user_id)
        meals = MealRepository(session, actor.user_id)
        portion_rows = PortionRepository(session, actor.user_id)
        entry = await entries.get(entry_id)
        if entry is None:
            raise NotFoundError()
        meal = await meals.get(entry_id)
        if meal is None:
            raise NotAMealError()
        current = (await portion_rows.for_meals([entry_id]))[entry_id]
        await entries.update(
            entry_id,
            **{
                name: value
                for name, value in (
                    ("local_date", local_date),
                    ("local_time", local_time),
                )
                if value is not KEEP
            },
        )
        if portions is KEEP:
            after = current
        else:
            after = await _set_portions(
                portion_rows,
                {"meal_id": entry_id},
                current,
                portions,
                by_person=by_person,
            )
        _portions_or_totals(
            bool(after),
            {name: written_totals.get(name, getattr(meal, name)) for name in NUTRIENTS},
        )
        written: dict[str, object] = dict(written_totals)
        if description is not KEEP:
            written["description"] = description
        marks = marks_after(
            meal.estimated, written_totals, totals_estimated, by_person=by_person
        )
        if set(marks) != set(meal.estimated):
            written["estimated"] = sorted(marks)
        await meals.update(entry_id, **written)
        await session.refresh(meal)
    return RecordedEntry(entry, None, meal, list(after))


def _volume_ml(volume: Volume | None) -> Decimal | None:
    return None if volume is None else to_metric(volume.value, volume.unit)


async def record_drink(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    *,
    entry_id: UUID,
    local_date: date,
    local_time: time | None = None,
    what: str | None = None,
    volume: Volume | None = None,
    calories: Decimal | None = None,
    estimated: Collection[str] = (),
) -> RecordedEntry:
    """Record a drink; a drink without calories stores them as absent (FOOD-5)."""
    values = {"volume_ml": _volume_ml(volume), "calories": calories}
    marks = marks_after(
        (), values, _checked(estimated, DRINK_ESTIMABLE), by_person=_by_person(actor)
    )
    async with unit_of_work(actor, sessions) as session:
        entry = await EntryRepository(session, actor.user_id).create(
            entry_id,
            kind="drink",
            local_date=local_date,
            local_time=local_time,
            source=actor.source,
            agent_id=actor.agent_id,
        )
        drink = await DrinkRepository(session, actor.user_id).create(
            entry_id,
            local_date=local_date,
            what=what,
            **values,
            estimated=sorted(marks),
        )
    return RecordedEntry(entry, None, drink=drink)


async def edit_drink(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    entry_id: UUID,
    *,
    local_date: date | _Keep = KEEP,
    local_time: time | None | _Keep = KEEP,
    what: str | None | _Keep = KEEP,
    volume: Volume | None | _Keep = KEEP,
    calories: Decimal | None | _Keep = KEEP,
    estimated: Collection[str] = (),
) -> RecordedEntry:
    """Set a drink's date, time, what it was, amount or calories; KEEP leaves one."""
    marked = _checked(estimated, DRINK_ESTIMABLE)
    async with unit_of_work(actor, sessions) as session:
        entries = EntryRepository(session, actor.user_id)
        drinks = DrinkRepository(session, actor.user_id)
        entry = await entries.get(entry_id)
        if entry is None:
            raise NotFoundError()
        drink = await drinks.get(entry_id)
        if drink is None:
            raise NotADrinkError()
        await entries.update(
            entry_id,
            **{
                name: value
                for name, value in (
                    ("local_date", local_date),
                    ("local_time", local_time),
                )
                if value is not KEEP
            },
        )
        values: dict[str, object] = {}
        if volume is not KEEP:
            values["volume_ml"] = _volume_ml(volume)
        if calories is not KEEP:
            values["calories"] = calories
        marks = marks_after(
            drink.estimated, values, marked, by_person=_by_person(actor)
        )
        written = dict(values)
        if what is not KEEP:
            written["what"] = what
        if set(marks) != set(drink.estimated):
            written["estimated"] = sorted(marks)
        await drinks.update(entry_id, **written)
        await session.refresh(drink)
    return RecordedEntry(entry, None, drink=drink)


def _words(words: Collection[str]) -> list[str]:
    """Lower-cased, trimmed and each once, in the order given."""
    return list(dict.fromkeys(w.strip().lower() for w in words if w.strip()))


def _name(name: str) -> str:
    if not name.strip():
        raise InvalidFoodError("name", "a usual meal needs a name")
    return name.strip()


async def save_usual_meal(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    *,
    usual_meal_id: UUID,
    name: str,
    words: Collection[str] = (),
    portions: Sequence[Mapping[str, Any]] = (),
    portions_estimated: Sequence[Collection[str]] | None = None,
    from_meal_id: UUID | None = None,
) -> RecordedUsualMeal:
    """Save a usual meal from given portions, or from a recorded meal.

    From a meal, its portions and their marks are copied (TDD 5.4); a meal of
    totals only becomes one portion holding its totals, named by its
    description.
    """
    if from_meal_id is not None and portions:
        raise InvalidFoodError(
            "from_meal_id", "a usual meal saved from a meal takes its portions"
        )
    clean_name = _name(name)
    async with unit_of_work(actor, sessions) as session:
        usual_meals = UsualMealRepository(session, actor.user_id)
        portion_rows = UsualMealPortionRepository(session, actor.user_id)
        repeat = await usual_meals.recorded(usual_meal_id)
        source: list[Any] = []
        if from_meal_id is not None and not repeat:
            meal = await MealRepository(session, actor.user_id).get(from_meal_id)
            # A live entry too: a meal's values outlive an entry deleted by a
            # release older than food (TDD 5.3).
            live = await EntryRepository(session, actor.user_id).get(from_meal_id)
            if meal is None or live is None:
                raise NotFoundError("No such meal.")
            source = (
                await PortionRepository(session, actor.user_id).for_meals(
                    [from_meal_id]
                )
            )[from_meal_id]
            if not source:
                source = [
                    Portion(
                        food=meal.description or clean_name,
                        amount=None,
                        **{n: getattr(meal, n) for n in NUTRIENTS},
                        labels=[],
                        estimated=list(meal.estimated),
                    )
                ]
        usual = await usual_meals.create(
            usual_meal_id,
            name=clean_name,
            words=_words(words),
            from_meal_id=from_meal_id,
        )
        parent = {"usual_meal_id": usual_meal_id}
        if from_meal_id is None:
            if repeat:
                stored = await portion_rows.for_usual_meals([usual_meal_id])
                _same_count(stored[usual_meal_id], portions)
            written = await _set_portions(
                portion_rows,
                parent,
                [],
                _new_portions(
                    usual_meal_id, portions, portions_estimated or [()] * len(portions)
                ),
                by_person=_by_person(actor),
            )
        elif not repeat:
            written = await _copy_portions(portion_rows, parent, usual_meal_id, source)
        else:
            written = (await portion_rows.for_usual_meals([usual_meal_id]))[
                usual_meal_id
            ]
    return RecordedUsualMeal(usual, written)


async def edit_usual_meal(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    usual_meal_id: UUID,
    *,
    name: str | _Keep = KEEP,
    words: Collection[str] | _Keep = KEEP,
    portions: Sequence[PortionChange] | _Keep = KEEP,
) -> RecordedUsualMeal:
    """Set a usual meal's name, words or portions; recorded meals keep theirs."""
    async with unit_of_work(actor, sessions) as session:
        usual_meals = UsualMealRepository(session, actor.user_id)
        portion_rows = UsualMealPortionRepository(session, actor.user_id)
        usual = await usual_meals.get(usual_meal_id)
        if usual is None:
            raise NotFoundError()
        written: dict[str, object] = {}
        if name is not KEEP:
            written["name"] = _name(name)
        if words is not KEEP:
            written["words"] = _words(words)
        await usual_meals.update(usual_meal_id, **written)
        current = (await portion_rows.for_usual_meals([usual_meal_id]))[usual_meal_id]
        if portions is KEEP:
            after = current
        else:
            after = await _set_portions(
                portion_rows,
                {"usual_meal_id": usual_meal_id},
                current,
                portions,
                by_person=_by_person(actor),
            )
    return RecordedUsualMeal(usual, list(after))


async def delete_usual_meal(
    sessions: async_sessionmaker[AsyncSession], actor: Actor, usual_meal_id: UUID
) -> None:
    """Remove a usual meal; meals recorded from it stay. Again changes nothing."""
    async with unit_of_work(actor, sessions) as session:
        await UsualMealPortionRepository(session, actor.user_id).soft_delete_of(
            usual_meal_id
        )
        await UsualMealRepository(session, actor.user_id).soft_delete(usual_meal_id)


async def list_usual_meals(
    sessions: async_sessionmaker[AsyncSession], user_id: UUID
) -> UsualMeals:
    async with sessions() as session:
        usual = UsualMealRepository(session, user_id)
        usual_meals = await usual.all()
        portions = await UsualMealPortionRepository(session, user_id).for_usual_meals(
            [meal.id for meal in usual_meals]
        )
        breakfast = await usual.most_recorded_before(BREAKFAST_BEFORE)
    return UsualMeals(
        [RecordedUsualMeal(meal, portions[meal.id]) for meal in usual_meals],
        breakfast,
    )


async def get_usual_meal(
    sessions: async_sessionmaker[AsyncSession], user_id: UUID, usual_meal_id: UUID
) -> RecordedUsualMeal:
    async with sessions() as session:
        usual = await UsualMealRepository(session, user_id).get(usual_meal_id)
        if usual is None:
            raise NotFoundError()
        portions = await UsualMealPortionRepository(session, user_id).for_usual_meals(
            [usual_meal_id]
        )
    return RecordedUsualMeal(usual, portions[usual_meal_id])


async def list_meals(
    sessions: async_sessionmaker[AsyncSession],
    user_id: UUID,
    *,
    q: str | None = None,
    before: date | None = None,
    limit: int = 10,
) -> list[RecordedEntry]:
    """The newest `limit` meals dated before `before`, newest first, whose
    description or a food contains `q` (T82)."""
    async with sessions() as session:
        found = await MealRepository(session, user_id).newest(
            q=q, before=before, limit=limit
        )
        return await recorded_entries(session, user_id, found)
