"""Entry and measurement tools: one per entries API operation (T11, T28, ADR 0008).

An agent can read the log, record and edit measurements, and delete any entry,
the person's too, as the agent mode allows: each write runs through the
catalog's write wrapper, so Read only refuses it, and the agent's credential
is the actor, so an entry it creates has the agent as its source while an edit
keeps the entry's source and the audit log names the agent (constitution 1.4).
An agent's write never clears an estimate mark (1.5, D10).

Replies are the API's responses (`dtos.entries.EntryOut`) with the person's own
words, such as a meal's description or a food's name, wrapped as untrusted
data (constitution 4.3). A tool call's `result` keeps references only.
"""

from datetime import date, time, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field, RootModel
from pydantic_core import to_jsonable_python

from koach.domain.measurements import MeasurementKind, MeasurementUnit
from koach.dtos.entries import (
    MeasurementEdit,
    entry_goals_out,
    entry_out,
)
from koach.services import entries, food, goal_links
from koach.services.tools import (
    UNTRUSTED_KEY,
    CatalogTool,
    ToolCallContext,
    ToolInput,
    ToolInputError,
    ToolOutcome,
)

# Free text in the entry and food DTOs: words the person or an agent wrote.
FREE_TEXT = frozenset(
    {"description", "food", "amount", "what", "name", "words", "agent_name", "note"}
)

# The longest span one read returns, as `GET /api/entries` allows.
MAX_SPAN = timedelta(days=366)


class LogReply(RootModel[dict[str, Any]]):
    """A tool's reply: the API's response, with free text wrapped as data."""


def _wrap(value: Any, free: bool = False) -> Any:
    if free and isinstance(value, str):
        return {UNTRUSTED_KEY: value}
    if isinstance(value, dict):
        return {key: _wrap(item, key in FREE_TEXT) for key, item in value.items()}
    if isinstance(value, list):
        return [_wrap(item, free) for item in value]
    return value


def log_reply(**parts: BaseModel | list[BaseModel] | UUID | None) -> LogReply:
    return LogReply(_wrap(to_jsonable_python(parts)))


def entry_outcome(recorded: entries.RecordedEntry) -> ToolOutcome:
    entry = recorded.entry
    return ToolOutcome(
        reply=log_reply(entry=entry_out(recorded)),
        result={
            "entry_id": str(entry.id),
            "kind": entry.kind,
            "local_date": entry.local_date.isoformat(),
        },
        entry_id=entry.id,
    )


# --- reads --------------------------------------------------------------------


class ListEntriesIn(ToolInput):
    """Entries dated `start` to `end` inclusive, at most a year apart: only
    measurements of `measurement_kind`, and only the newest `limit`, if given."""

    start: date
    end: date
    measurement_kind: MeasurementKind | None = None
    limit: int | None = Field(default=None, ge=1, le=50)


async def _list_entries(context: ToolCallContext, body: ListEntriesIn) -> ToolOutcome:
    if body.end < body.start or body.end - body.start > MAX_SPAN:
        raise ToolInputError("end is on or after start, at most a year later.")
    found = await entries.list_entries(
        context.sessions,
        context.actor.user_id,
        body.start,
        body.end,
        body.measurement_kind,
        body.limit,
    )
    return ToolOutcome(
        reply=log_reply(entries=[entry_out(recorded) for recorded in found]),
        result={
            "read": "entries",
            "from": body.start.isoformat(),
            "to": body.end.isoformat(),
        },
    )


class ReadEntryIn(ToolInput):
    entry_id: UUID


async def _read_entry(context: ToolCallContext, body: ReadEntryIn) -> ToolOutcome:
    found = await entries.get_entry(
        context.sessions, context.actor.user_id, body.entry_id
    )
    return ToolOutcome(
        reply=log_reply(entry=entry_out(found)),
        result={"read": "entry", "entry_id": str(body.entry_id)},
    )


class ListMealsIn(ToolInput):
    """The newest meals dated before `before`, newest first; `q` matches a
    meal's description or one of its foods, ignoring case."""

    q: str | None = Field(default=None, min_length=1, max_length=100)
    before: date | None = None
    limit: int = Field(default=10, ge=1, le=50)


async def _list_meals(context: ToolCallContext, body: ListMealsIn) -> ToolOutcome:
    found = await food.list_meals(
        context.sessions,
        context.actor.user_id,
        q=body.q,
        before=body.before,
        limit=body.limit,
    )
    return ToolOutcome(
        reply=log_reply(entries=[entry_out(recorded) for recorded in found]),
        # References only: `q` is the person's words.
        result={
            "read": "meals",
            **body.model_dump(mode="json", exclude_none=True, exclude={"q"}),
            "found": len(found),
        },
    )


# --- measurements -------------------------------------------------------------


class RecordEntryIn(ToolInput):
    """A measurement the person asked to record.

    Its flat `value` and `unit` predate the other entry tools' nested value;
    saved tool calls replay with these arguments, so the shape stays.
    """

    kind: MeasurementKind
    local_date: date
    local_time: time | None = None
    # Leave both out when the person gave no number: unknown, never 0.
    value: Decimal | None = Field(
        default=None, ge=0, max_digits=20, decimal_places=6, allow_inf_nan=False
    )
    unit: MeasurementUnit | None = None
    # True when the value is your estimate rather than the person's number.
    estimated: bool = False


class RecordedReply(BaseModel):
    entry_id: UUID
    kind: MeasurementKind
    local_date: date
    # Metric: steps as a count, sleep in hours, body weight in kg.
    value: Decimal | None


async def _record_entry(context: ToolCallContext, body: RecordEntryIn) -> ToolOutcome:
    if (body.value is None) != (body.unit is None):
        raise ToolInputError("Give a value with its unit, or neither.")
    quantity = (
        entries.Quantity(body.value, body.unit)
        if body.value is not None and body.unit is not None
        else None
    )
    recorded = await entries.record_measurement(
        context.sessions,
        context.actor,
        # The same Turn and position always record the same entry (5.7).
        entry_id=context.derived_id(),
        kind=body.kind,
        local_date=body.local_date,
        local_time=body.local_time,
        quantity=quantity,
        estimated=("value",) if body.estimated and quantity else (),
    )
    entry_id = recorded.entry.id
    return ToolOutcome(
        reply=RecordedReply(
            entry_id=entry_id,
            kind=body.kind,
            local_date=body.local_date,
            value=recorded.measurement.value if recorded.measurement else None,
        ),
        result={
            "entry_id": str(entry_id),
            "kind": body.kind,
            "local_date": body.local_date.isoformat(),
        },
        entry_id=entry_id,
    )


class EditMeasurementIn(ToolInput, MeasurementEdit):
    """Set the fields given; one left out keeps its value, `null` clears it."""

    entry_id: UUID
    # True when the new value is your estimate rather than the person's number.
    estimated: bool = False


async def _edit_measurement(
    context: ToolCallContext, body: EditMeasurementIn
) -> ToolOutcome:
    given = body.model_fields_set
    if body.estimated and body.value is None:
        raise ToolInputError("Only a value you give can be your estimate.")
    value = body.value
    recorded = await entries.edit_measurement(
        context.sessions,
        context.actor,
        body.entry_id,
        local_date=body.local_date or entries.KEEP,
        local_time=body.local_time if "local_time" in given else entries.KEEP,
        quantity=(
            entries.KEEP
            if "value" not in given
            else None
            if value is None
            else entries.Quantity(value.value, value.unit)
        ),
        estimated=("value",) if body.estimated else (),
    )
    return entry_outcome(recorded)


# --- any entry ----------------------------------------------------------------


class DeleteEntryIn(ToolInput):
    entry_id: UUID


class DeletedReply(BaseModel):
    entry_id: UUID
    deleted: bool


async def _delete_entry(context: ToolCallContext, body: DeleteEntryIn) -> ToolOutcome:
    await entries.delete_entry(context.sessions, context.actor, body.entry_id)
    return ToolOutcome(
        reply=DeletedReply(entry_id=body.entry_id, deleted=True),
        result={"deleted": str(body.entry_id)},
    )


class SetEntryGoalsIn(ToolInput):
    """The goals an entry served and its focus, or `none: true` for No goal.
    The focus counts toward too; no goals and no `none` is undecided."""

    entry_id: UUID
    goal_ids: list[UUID] = Field(default_factory=list, max_length=50)
    focus_goal_id: UUID | None = None
    none: bool = False


async def _set_entry_goals(
    context: ToolCallContext, body: SetEntryGoalsIn
) -> ToolOutcome:
    found = await goal_links.set_entry_goals(
        context.sessions,
        context.actor,
        body.entry_id,
        goal_ids=body.goal_ids,
        focus_goal_id=body.focus_goal_id,
        none=body.none,
    )
    return ToolOutcome(
        reply=entry_goals_out(found),
        result={"entry_id": str(body.entry_id), "goal_links": found.goal_links},
    )


ENTRY_TOOLS: tuple[CatalogTool, ...] = (
    CatalogTool(
        name="list_entries",
        description=(
            "The person's log between two dates: measurements, meals, drinks, "
            "reflections and training sessions, oldest first, with who recorded "
            "each. Use read_training_session for a session's sets."
        ),
        operation="GET /api/entries",
        input=ListEntriesIn,
        run=_list_entries,
        writes=False,
    ),
    CatalogTool(
        name="list_meals",
        description=(
            "The person's meals, newest first, with their foods: the newest "
            "before a date, or those whose description or a food contains q, "
            "such as the last time they ate salmon. Use it instead of guessing "
            "a date range for list_entries."
        ),
        operation="GET /api/meals",
        input=ListMealsIn,
        run=_list_meals,
        writes=False,
    ),
    CatalogTool(
        name="read_entry",
        description="One entry of any kind, with its values.",
        operation="GET /api/entries/{entry_id}",
        input=ReadEntryIn,
        run=_read_entry,
        writes=False,
    ),
    CatalogTool(
        name="record_entry",
        description=(
            "Record a measurement the person explicitly asked you to record: steps, "
            "sleep (hours, on the day they woke) or body weight. Steps and sleep are "
            "a day's total, so recording one replaces that day's. Leave the value out "
            "if they gave none."
        ),
        operation="POST /api/measurements",
        input=RecordEntryIn,
        run=_record_entry,
        writes=True,
        creates=True,
    ),
    CatalogTool(
        name="edit_measurement",
        description=(
            "Change a measurement's date, time or value as the person asked, "
            "whoever recorded it. `value: null` makes it unknown. An estimate "
            "mark stays: only the person clears one."
        ),
        operation="PATCH /api/measurements/{entry_id}",
        input=EditMeasurementIn,
        run=_edit_measurement,
        writes=True,
    ),
    CatalogTool(
        name="delete_entry",
        description=(
            "Delete an entry of any kind the person asked you to delete, whoever "
            "recorded it: a measurement, meal, drink, reflection or training "
            "session with its sets. Deleting again changes nothing."
        ),
        operation="DELETE /api/entries/{entry_id}",
        input=DeleteEntryIn,
        run=_delete_entry,
        writes=True,
        deletes=True,
    ),
    CatalogTool(
        name="set_entry_goals",
        description=(
            "Set the goals a session (or any entry) served, as the person said: "
            "goal_ids from read_current_season, and focus_goal_id for the one "
            "it was mainly for. This replaces its links. none: true records "
            "the person's explicit No goal. Never guess: a session they said "
            "nothing about stays as it is."
        ),
        operation="PUT /api/entries/{entry_id}/goals",
        input=SetEntryGoalsIn,
        run=_set_entry_goals,
        writes=True,
    ),
)
