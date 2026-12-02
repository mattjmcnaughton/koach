"""Food tools: meals, drinks and usual meals, one per food API operation (T12, T28).

An agent can record and edit any meal or drink, the person's too, and save,
edit and remove usual meals, as the agent mode allows (ADR 0008). Reading and
deleting a meal or drink are the entry tools `read_entry`, `list_entries` and
`delete_entry`. Each write runs through the catalog's write wrapper, so Read
only refuses it; a meal or drink an agent records has the agent as its source,
an edit keeps the entry's source, and the audit log names the agent (1.4).

Each tool takes its API operation's fields, without the `id` a create takes:
the ID comes from the Turn and position, or an external agent's own (3.4).
Agents also say which values are their estimates; a mark an agent's write adds
stays until the person sets the value (constitution 1.5, D10). Recording a
meal from a usual meal copies its portions and marks (D5), so they cannot be
altered on the way. Replies wrap the person's words as untrusted data (4.3).
"""

from datetime import date, time
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, StringConstraints

from koach.domain.food import Nutrient
from koach.dtos.food import (
    Amount,
    DrinkEdit,
    MealEdit,
    Name,
    Nutrients,
    PortionEdit,
    PortionIn,
    UsualMealEdit,
    UsualMealOut,
    UsualMealsOut,
    VolumeIn,
    WordList,
    Words,
)
from koach.services import entries, food
from koach.services.tools import (
    CatalogTool,
    ToolCallContext,
    ToolInput,
    ToolOutcome,
)
from koach.services.tools.entries import entry_outcome, log_reply

PortionMark = Literal["amount", Nutrient]
DrinkMark = Literal["volume", "calories"]


def _volume(volume: VolumeIn | None) -> food.Volume | None:
    return None if volume is None else food.Volume(volume.value, volume.unit)


class PortionArg(ToolInput, PortionIn):
    # Which of this portion's values are your estimates.
    estimated: list[PortionMark] = Field(default_factory=list)

    def values(self) -> dict:
        return self.model_dump(exclude={"estimated"})


class PortionEditArg(ToolInput, PortionEdit):
    """A portion of the whole new list: a new `id` adds it, a known one sets it."""

    estimated: list[PortionMark] = Field(default_factory=list)

    def values(self) -> dict:
        return {
            name: getattr(self, name)
            for name in self.model_fields_set - {"id", "estimated"}
        }


def _changes(portions: list[PortionEditArg]) -> list[food.PortionChange]:
    return [food.PortionChange(p.id, p.values(), p.estimated) for p in portions]


# --- meals --------------------------------------------------------------------

# Tighter than the API's limit, which the person's own form keeps.
MealName = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=60),
    Field(
        description=(
            "The log's title for the meal: a few words naming the food, such "
            'as "Fairlife protein shake". Never how you estimated it or what '
            "the person said."
        )
    ),
]


class RecordMealIn(ToolInput):
    """Portions, totals only, or `usual_meal_id`; only `local_date` is needed."""

    local_date: date
    local_time: time | None = None
    description: MealName | None = None
    totals: Nutrients | None = None
    portions: list[PortionArg] = Field(default_factory=list, max_length=50)
    usual_meal_id: UUID | None = None
    # Which totals are your estimates, for a meal without portions.
    totals_estimated: list[Nutrient] = Field(default_factory=list)


async def _record_meal(context: ToolCallContext, body: RecordMealIn) -> ToolOutcome:
    recorded = await food.record_meal(
        context.sessions,
        context.actor,
        entry_id=context.derived_id(),
        local_date=body.local_date,
        local_time=body.local_time,
        description=body.description,
        totals=None if body.totals is None else body.totals.given(),
        totals_estimated=body.totals_estimated,
        portions=[p.values() for p in body.portions],
        portions_estimated=[p.estimated for p in body.portions],
        usual_meal_id=body.usual_meal_id,
    )
    return entry_outcome(recorded)


class EditMealIn(ToolInput, MealEdit):
    """Set the fields given; `portions`, when given, is the whole new list."""

    entry_id: UUID
    description: MealName | None = None
    portions: list[PortionEditArg] | None = Field(default=None, max_length=50)
    totals_estimated: list[Nutrient] = Field(default_factory=list)


async def _edit_meal(context: ToolCallContext, body: EditMealIn) -> ToolOutcome:
    given = body.model_fields_set
    keep = entries.KEEP
    recorded = await food.edit_meal(
        context.sessions,
        context.actor,
        body.entry_id,
        local_date=body.local_date or keep,
        local_time=body.local_time if "local_time" in given else keep,
        description=body.description if "description" in given else keep,
        totals=None if body.totals is None else body.totals.given(),
        totals_estimated=body.totals_estimated,
        portions=keep if body.portions is None else _changes(body.portions),
    )
    return entry_outcome(recorded)


# --- drinks -------------------------------------------------------------------


class RecordDrinkIn(ToolInput):
    """Only `local_date` is needed; leave out what the person didn't say."""

    local_date: date
    local_time: time | None = None
    what: Words | None = None
    volume: VolumeIn | None = None
    calories: Amount | None = None
    estimated: list[DrinkMark] = Field(default_factory=list)


def _drink_marks(marks: list[DrinkMark]) -> list[str]:
    return ["volume_ml" if mark == "volume" else mark for mark in marks]


async def _record_drink(context: ToolCallContext, body: RecordDrinkIn) -> ToolOutcome:
    recorded = await food.record_drink(
        context.sessions,
        context.actor,
        entry_id=context.derived_id(),
        local_date=body.local_date,
        local_time=body.local_time,
        what=body.what,
        volume=_volume(body.volume),
        calories=body.calories,
        estimated=_drink_marks(body.estimated),
    )
    return entry_outcome(recorded)


class EditDrinkIn(ToolInput, DrinkEdit):
    """Set the fields given; `null` clears one."""

    entry_id: UUID
    estimated: list[DrinkMark] = Field(default_factory=list)


async def _edit_drink(context: ToolCallContext, body: EditDrinkIn) -> ToolOutcome:
    given = body.model_fields_set
    keep = entries.KEEP
    recorded = await food.edit_drink(
        context.sessions,
        context.actor,
        body.entry_id,
        local_date=body.local_date or keep,
        local_time=body.local_time if "local_time" in given else keep,
        what=body.what if "what" in given else keep,
        volume=_volume(body.volume) if "volume" in given else keep,
        calories=body.calories if "calories" in given else keep,
        estimated=_drink_marks(body.estimated),
    )
    return entry_outcome(recorded)


# --- usual meals --------------------------------------------------------------


def _usual_outcome(saved: food.RecordedUsualMeal) -> ToolOutcome:
    usual_id = saved.usual_meal.id
    return ToolOutcome(
        reply=log_reply(usual_meal=UsualMealOut.of(saved.usual_meal, saved.portions)),
        result={"usual_meal_id": str(usual_id)},
        usual_meal_id=usual_id,
    )


class ReadUsualMealsIn(ToolInput):
    pass


async def _read_usual_meals(
    context: ToolCallContext, _: ReadUsualMealsIn
) -> ToolOutcome:
    saved = await food.list_usual_meals(context.sessions, context.actor.user_id)
    return ToolOutcome(
        # The API's response, field by field: the meals and the usual breakfast.
        reply=log_reply(**dict(UsualMealsOut.of(saved))),
        result={"read": "usual_meals"},
    )


class ReadUsualMealIn(ToolInput):
    usual_meal_id: UUID


async def _read_usual_meal(
    context: ToolCallContext, body: ReadUsualMealIn
) -> ToolOutcome:
    saved = await food.get_usual_meal(
        context.sessions, context.actor.user_id, body.usual_meal_id
    )
    return ToolOutcome(
        reply=log_reply(usual_meal=UsualMealOut.of(saved.usual_meal, saved.portions)),
        result={"read": "usual_meal", "usual_meal_id": str(body.usual_meal_id)},
    )


class SaveUsualMealIn(ToolInput):
    """From portions, or from a recorded meal with `from_meal_id`."""

    name: Name
    words: WordList = Field(default_factory=list)
    portions: list[PortionArg] = Field(default_factory=list, max_length=50)
    from_meal_id: UUID | None = None


async def _save_usual_meal(
    context: ToolCallContext, body: SaveUsualMealIn
) -> ToolOutcome:
    saved = await food.save_usual_meal(
        context.sessions,
        context.actor,
        usual_meal_id=context.derived_id(),
        name=body.name,
        words=body.words,
        portions=[p.values() for p in body.portions],
        portions_estimated=[p.estimated for p in body.portions],
        from_meal_id=body.from_meal_id,
    )
    return _usual_outcome(saved)


class EditUsualMealIn(ToolInput, UsualMealEdit):
    """Set the fields given; `portions`, when given, is the whole new list."""

    usual_meal_id: UUID
    portions: list[PortionEditArg] | None = Field(default=None, max_length=50)


async def _edit_usual_meal(
    context: ToolCallContext, body: EditUsualMealIn
) -> ToolOutcome:
    keep = entries.KEEP
    saved = await food.edit_usual_meal(
        context.sessions,
        context.actor,
        body.usual_meal_id,
        name=keep if body.name is None else body.name,
        words=keep if body.words is None else body.words,
        portions=keep if body.portions is None else _changes(body.portions),
    )
    return _usual_outcome(saved)


class DeleteUsualMealIn(ToolInput):
    usual_meal_id: UUID


class DeletedUsualMealReply(BaseModel):
    usual_meal_id: UUID
    deleted: bool


async def _delete_usual_meal(
    context: ToolCallContext, body: DeleteUsualMealIn
) -> ToolOutcome:
    await food.delete_usual_meal(context.sessions, context.actor, body.usual_meal_id)
    return ToolOutcome(
        reply=DeletedUsualMealReply(usual_meal_id=body.usual_meal_id, deleted=True),
        result={"deleted_usual_meal": str(body.usual_meal_id)},
        usual_meal_id=body.usual_meal_id,
    )


FOOD_TOOLS: tuple[CatalogTool, ...] = (
    CatalogTool(
        name="record_meal",
        description=(
            "Record a meal the person asked you to record: a short description "
            "naming the food, which the log shows as its title, and its portions "
            "(each a food with what they said of its amount, nutrients and "
            "labels), or totals only, or a usual meal by `usual_meal_id`. "
            "Calories in kcal, "
            "protein, carbs and fat in grams, fibre_g, sugar_g and "
            "saturated_fat_g in grams and sodium_mg in milligrams. Mark your "
            "estimates; leave out what is unknown."
        ),
        operation="POST /api/meals",
        input=RecordMealIn,
        run=_record_meal,
        writes=True,
        creates=True,
    ),
    CatalogTool(
        name="edit_meal",
        description=(
            "Change a meal as the person asked, whoever recorded it. `portions` "
            "is the whole new list: keep each portion's `id` to change it, a new "
            "`id` adds one, and one left out is removed. Estimate marks stay."
        ),
        operation="PATCH /api/meals/{entry_id}",
        input=EditMealIn,
        run=_edit_meal,
        writes=True,
    ),
    CatalogTool(
        name="record_drink",
        description=(
            "Record a drink the person asked you to record: what it was, and "
            "what they said of its amount (ml or fl_oz) and calories."
        ),
        operation="POST /api/drinks",
        input=RecordDrinkIn,
        run=_record_drink,
        writes=True,
        creates=True,
    ),
    CatalogTool(
        name="edit_drink",
        description=(
            "Change a drink as the person asked, whoever recorded it. Estimate "
            "marks stay."
        ),
        operation="PATCH /api/drinks/{entry_id}",
        input=EditDrinkIn,
        run=_edit_drink,
        writes=True,
    ),
    CatalogTool(
        name="read_usual_meals",
        description=(
            "The person's usual meals by name, with the words they call them "
            "and their portions."
        ),
        operation="GET /api/usual-meals",
        input=ReadUsualMealsIn,
        run=_read_usual_meals,
        writes=False,
    ),
    CatalogTool(
        name="read_usual_meal",
        description="One usual meal with its portions.",
        operation="GET /api/usual-meals/{usual_meal_id}",
        input=ReadUsualMealIn,
        run=_read_usual_meal,
        writes=False,
    ),
    CatalogTool(
        name="save_usual_meal",
        description=(
            "Save a usual meal the person asked for, from portions or from a "
            "recorded meal (`from_meal_id`), with its name and the words they "
            "use for it."
        ),
        operation="POST /api/usual-meals",
        input=SaveUsualMealIn,
        run=_save_usual_meal,
        writes=True,
        creates=True,
    ),
    CatalogTool(
        name="edit_usual_meal",
        description=(
            "Change a usual meal's name, words or portions as the person asked. "
            "Meals already recorded from it keep their portions."
        ),
        operation="PATCH /api/usual-meals/{usual_meal_id}",
        input=EditUsualMealIn,
        run=_edit_usual_meal,
        writes=True,
    ),
    CatalogTool(
        name="delete_usual_meal",
        description=(
            "Remove a usual meal the person asked you to remove. Meals recorded "
            "from it stay as they are."
        ),
        operation="DELETE /api/usual-meals/{usual_meal_id}",
        input=DeleteUsualMealIn,
        run=_delete_usual_meal,
        writes=True,
        deletes=True,
    ),
)
