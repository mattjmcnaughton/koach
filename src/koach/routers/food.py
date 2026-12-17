"""Meals, drinks and usual meals (T12): the person's own, from the browser.

Agents record through the tool catalog (T19, T20), which calls the same
services with an agent actor; these routes are the person's, so every write
here has the person as its source (constitution 1.4). Reading and deleting a
meal or drink are the shared `/api/entries` routes; `GET /api/meals` finds
meals by their words, newest first (T82).
"""

from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Response, status

from koach.dependencies import CurrentUserDep, Sessions
from koach.dtos.entries import EntriesOut, EntryOut, entry_out
from koach.dtos.food import (
    DrinkEdit,
    DrinkIn,
    MealEdit,
    MealIn,
    PortionEdit,
    UsualMealEdit,
    UsualMealIn,
    UsualMealOffers,
    UsualMealOut,
    UsualMealsOut,
    VolumeIn,
)
from koach.routers.entries import _person
from koach.services import entries, food, usual_meal_runs

router = APIRouter(prefix="/api", tags=["food"])


def _volume(volume: VolumeIn | None) -> food.Volume | None:
    return None if volume is None else food.Volume(volume.value, volume.unit)


def _changes(portions: list[PortionEdit]) -> list[food.PortionChange]:
    return [food.PortionChange(p.id, p.values()) for p in portions]


def _usual(saved: food.RecordedUsualMeal) -> UsualMealOut:
    return UsualMealOut.of(saved.usual_meal, saved.portions)


@router.get("/meals")
async def read_meals(
    user: CurrentUserDep,
    sessions: Sessions,
    response: Response,
    q: Annotated[str | None, Query(min_length=1, max_length=100)] = None,
    before: date | None = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 10,
) -> EntriesOut:
    """The newest `limit` meals dated before `before`, newest first (T82).

    `q` matches a meal's description or one of its foods, ignoring case.
    """
    response.headers["Cache-Control"] = "no-store"
    found = await food.list_meals(
        sessions, user.user_id, q=q, before=before, limit=limit
    )
    return EntriesOut(entries=[entry_out(recorded) for recorded in found])


@router.post("/meals")
async def record_meal(
    body: MealIn, user: CurrentUserDep, sessions: Sessions
) -> EntryOut:
    """Record a meal with portions, with totals only, or from a usual meal."""
    recorded = await food.record_meal(
        sessions,
        _person(user),
        entry_id=body.id,
        local_date=body.local_date,
        local_time=body.local_time,
        description=body.description,
        totals=None if body.totals is None else body.totals.given(),
        portions=[portion.values() for portion in body.portions],
        usual_meal_id=body.usual_meal_id,
    )
    return entry_out(recorded)


@router.patch("/meals/{entry_id}")
async def edit_meal(
    entry_id: UUID, body: MealEdit, user: CurrentUserDep, sessions: Sessions
) -> EntryOut:
    """Change a meal; `portions`, when sent, is the whole list."""
    given = body.model_fields_set
    recorded = await food.edit_meal(
        sessions,
        _person(user),
        entry_id,
        local_date=body.local_date or entries.KEEP,
        local_time=body.local_time if "local_time" in given else entries.KEEP,
        description=body.description if "description" in given else entries.KEEP,
        totals=None if body.totals is None else body.totals.given(),
        portions=entries.KEEP if body.portions is None else _changes(body.portions),
    )
    return entry_out(recorded)


@router.post("/drinks")
async def record_drink(
    body: DrinkIn, user: CurrentUserDep, sessions: Sessions
) -> EntryOut:
    """Record a drink: what it was, and optionally how much and its calories."""
    recorded = await food.record_drink(
        sessions,
        _person(user),
        entry_id=body.id,
        local_date=body.local_date,
        local_time=body.local_time,
        what=body.what,
        volume=_volume(body.volume),
        calories=body.calories,
    )
    return entry_out(recorded)


@router.patch("/drinks/{entry_id}")
async def edit_drink(
    entry_id: UUID, body: DrinkEdit, user: CurrentUserDep, sessions: Sessions
) -> EntryOut:
    given = body.model_fields_set
    keep = entries.KEEP
    recorded = await food.edit_drink(
        sessions,
        _person(user),
        entry_id,
        local_date=body.local_date or keep,
        local_time=body.local_time if "local_time" in given else keep,
        what=body.what if "what" in given else keep,
        volume=_volume(body.volume) if "volume" in given else keep,
        calories=body.calories if "calories" in given else keep,
    )
    return entry_out(recorded)


@router.get("/usual-meals")
async def read_usual_meals(
    user: CurrentUserDep, sessions: Sessions, response: Response
) -> UsualMealsOut:
    """The User's usual meals, by name, with their portions and words."""
    response.headers["Cache-Control"] = "no-store"
    return UsualMealsOut.of(await food.list_usual_meals(sessions, user.user_id))


@router.get("/usual-meals/{usual_meal_id}")
async def read_usual_meal(
    usual_meal_id: UUID, user: CurrentUserDep, sessions: Sessions, response: Response
) -> UsualMealOut:
    response.headers["Cache-Control"] = "no-store"
    return _usual(await food.get_usual_meal(sessions, user.user_id, usual_meal_id))


@router.post("/usual-meals")
async def save_usual_meal(
    body: UsualMealIn, user: CurrentUserDep, sessions: Sessions
) -> UsualMealOut:
    """Save a usual meal from portions, or from a recorded meal with its marks."""
    saved = await food.save_usual_meal(
        sessions,
        _person(user),
        usual_meal_id=body.id,
        name=body.name,
        words=body.words,
        portions=[portion.values() for portion in body.portions],
        from_meal_id=body.from_meal_id,
    )
    return _usual(saved)


@router.get("/usual-meal-offers")
async def read_usual_meal_offers(
    user: CurrentUserDep, sessions: Sessions, response: Response
) -> UsualMealOffers:
    """How long Koach waits before offering the same usual meal again."""
    response.headers["Cache-Control"] = "no-store"
    weeks = await usual_meal_runs.read_back_off(sessions, _person(user))
    return UsualMealOffers(back_off_weeks=weeks)


@router.put("/usual-meal-offers")
async def set_usual_meal_offers(
    body: UsualMealOffers, user: CurrentUserDep, sessions: Sessions
) -> UsualMealOffers:
    """Set the weeks after Yes or Not now before the same foods are offered
    again; null is never."""
    weeks = await usual_meal_runs.set_back_off(
        sessions, _person(user), body.back_off_weeks
    )
    return UsualMealOffers(back_off_weeks=weeks)


@router.patch("/usual-meals/{usual_meal_id}")
async def edit_usual_meal(
    usual_meal_id: UUID, body: UsualMealEdit, user: CurrentUserDep, sessions: Sessions
) -> UsualMealOut:
    """Change a usual meal. Meals already recorded from it never change."""
    keep = entries.KEEP
    saved = await food.edit_usual_meal(
        sessions,
        _person(user),
        usual_meal_id,
        name=keep if body.name is None else body.name,
        words=keep if body.words is None else body.words,
        portions=keep if body.portions is None else _changes(body.portions),
    )
    return _usual(saved)


@router.delete("/usual-meals/{usual_meal_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_usual_meal(
    usual_meal_id: UUID, user: CurrentUserDep, sessions: Sessions
) -> None:
    """Remove a usual meal; meals recorded from it stay. Again changes nothing."""
    await food.delete_usual_meal(sessions, _person(user), usual_meal_id)
