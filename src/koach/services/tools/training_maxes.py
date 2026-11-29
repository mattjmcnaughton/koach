"""Catalog tools for training maxes (T47, TRN-7a, ADR 0008).

One tool per API operation, each calling the service that operation calls. A
training max is the person's own number (constitution 1.6): an agent sets one
only when the person asks, with the number they state, never one it worked
out. Writes go through `call_tool`, so the agent mode applies (Read only
refuses them) and the audit log names the agent. Setting a date again sets the
same value, so a repeated call writes nothing (3.4). Loads in replies are kg.
"""

from datetime import date
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel

from koach.models.training_maxes import TrainingMax
from koach.services import training_maxes
from koach.services.tools import CatalogTool, ToolCallContext, ToolInput, ToolOutcome
from koach.services.tools.training import LoadArg
from koach.services.training import kilograms


class TrainingMaxReply(BaseModel):
    effective_from: date
    load_kg: Decimal


def _max(row: TrainingMax) -> TrainingMaxReply:
    return TrainingMaxReply(effective_from=row.effective_from, load_kg=row.load_kg)


def _refs(exercise_id: UUID, effective_from: date | None = None) -> dict[str, str]:
    refs = {"exercise_id": str(exercise_id)}
    if effective_from is not None:
        refs["effective_from"] = effective_from.isoformat()
    return refs


class ReadTrainingMaxesIn(ToolInput):
    exercise_id: UUID


class TrainingMaxesReply(BaseModel):
    exercise_id: UUID
    training_maxes: list[TrainingMaxReply]


async def _read(context: ToolCallContext, body: ReadTrainingMaxesIn) -> ToolOutcome:
    found = await training_maxes.list_training_maxes(
        context.sessions, context.actor.user_id, body.exercise_id
    )
    return ToolOutcome(
        reply=TrainingMaxesReply(
            exercise_id=body.exercise_id, training_maxes=[_max(t) for t in found]
        ),
        result={"read": "training_maxes", **_refs(body.exercise_id)},
    )


class SetTrainingMaxIn(ToolInput):
    exercise_id: UUID
    effective_from: date
    load: LoadArg


async def _set(context: ToolCallContext, body: SetTrainingMaxIn) -> ToolOutcome:
    written = await training_maxes.set_training_max(
        context.sessions,
        context.actor,
        body.exercise_id,
        body.effective_from,
        kilograms(body.load.value, body.load.unit),
    )
    return ToolOutcome(
        reply=_max(written), result=_refs(body.exercise_id, body.effective_from)
    )


class ClearTrainingMaxIn(ToolInput):
    exercise_id: UUID
    effective_from: date


class ClearedReply(BaseModel):
    exercise_id: UUID
    effective_from: date
    cleared: bool


async def _clear(context: ToolCallContext, body: ClearTrainingMaxIn) -> ToolOutcome:
    await training_maxes.clear_training_max(
        context.sessions, context.actor, body.exercise_id, body.effective_from
    )
    return ToolOutcome(
        reply=ClearedReply(
            exercise_id=body.exercise_id,
            effective_from=body.effective_from,
            cleared=True,
        ),
        result=_refs(body.exercise_id, body.effective_from),
    )


TRAINING_MAX_TOOLS: tuple[CatalogTool, ...] = (
    CatalogTool(
        name="read_training_maxes",
        description=(
            "An exercise's training maxes, by date, in kg. Each applies from its "
            "date until a later one; percentage set targets resolve against it."
        ),
        operation="GET /api/exercises/{exercise_id}/training-maxes",
        input=ReadTrainingMaxesIn,
        run=_read,
        writes=False,
    ),
    CatalogTool(
        name="set_training_max",
        description=(
            "Set an exercise's training max from a date, only when the person asks "
            "and with the number they state: it is theirs, never your estimate. "
            "Only exercises measured by reps take one. Setting a date again "
            "replaces that date's; earlier workouts keep reading the earlier one."
        ),
        operation="PUT /api/exercises/{exercise_id}/training-maxes/{effective_from}",
        input=SetTrainingMaxIn,
        run=_set,
        writes=True,
    ),
    CatalogTool(
        name="clear_training_max",
        description=(
            "Remove the training max an exercise has from a date; the one before "
            "it applies again."
        ),
        operation="DELETE /api/exercises/{exercise_id}/training-maxes/{effective_from}",
        input=ClearTrainingMaxIn,
        run=_clear,
        writes=True,
        deletes=True,
    ),
)
