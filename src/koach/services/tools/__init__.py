"""The tool catalog: every tool an agent may call, and the wrapper that runs it.

One catalog serves the built-in agent and, from D15, the MCP server, so the
two cannot drift (constitution 3.3, TDD 8a). Each tool calls exactly one
service operation, the one an API operation also calls, and names that API
operation; `tests/unit/test_catalog.py` checks it against `docs/openapi.json`.

`call_tool` runs a tool for an agent Turn and saves its tool call (TDD 5.7):
- a **read** runs, then its tool call is saved as `done`;
- a **write** runs in one transaction with its tool call's row, so an entry
  and the record of the call that made it commit together or not at all. In
  that transaction it first reads the agent mode `FOR SHARE`; in Read only it
  is refused with `403 agent_mode_read_only` before the operation runs. The
  operation receives a sessionmaker that joins this transaction, so a service
  operation that opens its own `unit_of_work` commits with the tool call;
- a call that fails saves its tool call as `failed`, in its own transaction;
- running the same Turn's call at the same position again returns the saved
  result and runs nothing, so an agent-created ID derived from the Turn and
  the position is created once (constitution 3.4).

A tool's `result` holds references only, such as IDs and date spans, never a
copy of what was recorded. A read also keeps its reply, capped at
`REPLY_CAP` characters, so a later Turn's model sees what it returned (5.7);
it stays in Postgres, and telemetry keeps no SQL parameters. Free text a tool
returns, such as a note, is `UntrustedText`, which reaches the model wrapped as
data (constitution 4.3).
"""

import json
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import date, time
from decimal import Decimal
from typing import Annotated, Any, Literal
from uuid import UUID

import structlog
from pydantic import BaseModel, ConfigDict, PlainSerializer, ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from koach.domain.measurements import MeasurementKind, MeasurementUnit
from koach.errors import AppError
from koach.models.conversation import ToolCall
from koach.models.profiles import AgentMode, Units
from koach.repositories.base import ConflictError
from koach.services.agent_mode import AgentModeReadOnlyError, mode_for_write
from koach.services.entries import Quantity, record_measurement
from koach.services.profile import get_profile
from koach.services.unit_of_work import Actor, unit_of_work

log = structlog.get_logger(__name__)

# What the model is told about a wrapped value, here and in its instructions.
UNTRUSTED_KEY = "untrusted_text"

UntrustedText = Annotated[
    str, PlainSerializer(lambda value: {UNTRUSTED_KEY: value}, when_used="always")
]
"""Free text from the log, sent to the model as `{"untrusted_text": ...}`.

Inside a JSON string no closing tag or quote can break out of the wrapper.
"""

ToolStatus = Literal["done", "failed"]

# The most of a read's reply a tool call keeps, in characters of its JSON.
REPLY_CAP = 16_000
TRUNCATED = " …[truncated]"


def kept_reply(reply: dict[str, Any]) -> dict[str, Any] | str:
    """A read's reply as its tool call keeps it: whole, or cut with a marker."""
    text = json.dumps(reply, ensure_ascii=False)
    return reply if len(text) <= REPLY_CAP else text[:REPLY_CAP] + TRUNCATED


class ToolInput(BaseModel):
    """A tool's arguments. Unknown fields are refused, as in every write DTO."""

    model_config = ConfigDict(extra="forbid")


@dataclass(frozen=True)
class ToolCallContext:
    """What a tool runs with: the agent actor, and this call's place in its Turn.

    For a write, `sessions` joins the write's transaction.
    """

    sessions: async_sessionmaker[AsyncSession]
    actor: Actor
    turn_id: UUID
    position: int
    # The ID an external agent chose for what this call creates (TDD 8a).
    client_id: UUID | None = None

    def derived_id(self) -> UUID:
        """The ID of what this call creates.

        An external agent's own ID when it sent one, so its retry returns the
        original; otherwise the same for the same Turn and position (5.7).
        """
        if self.client_id is not None:
            return self.client_id
        return uuid.uuid5(self.turn_id, str(self.position))


@dataclass(frozen=True)
class ToolOutcome:
    """A tool's reply to the model, and the references its tool call keeps."""

    reply: BaseModel
    result: dict[str, Any]
    entry_id: UUID | None = None
    usual_meal_id: UUID | None = None


@dataclass(frozen=True)
class CatalogTool:
    name: str
    description: str
    # The API operation it calls, as "METHOD /path" in docs/openapi.json.
    operation: str
    input: type[ToolInput]
    run: Callable[[ToolCallContext, Any], Awaitable[ToolOutcome]]
    writes: bool
    # A create takes a client-chosen ID over MCP (constitution 3.4).
    creates: bool = False
    # A delete: MCP marks it `destructiveHint`.
    deletes: bool = False


@dataclass(frozen=True)
class ToolCallResult:
    """What `call_tool` returns: the saved tool call and the reply for the model."""

    position: int
    tool: str
    status: ToolStatus
    reply: dict[str, Any]
    result: dict[str, Any]
    entry_id: UUID | None = None


class ToolInputError(AppError):
    """The model's arguments do not fit the tool; it may try again."""

    status_code = 422
    code = "validation_failed"


class UnknownToolError(AppError):
    status_code = 404
    code = "unknown_tool"

    def __init__(self, name: str) -> None:
        super().__init__(f"There is no tool called {name}.")


# --- read_profile -------------------------------------------------------------


class ReadProfileIn(ToolInput):
    pass


class ProfileReply(BaseModel):
    time_zone: str
    units: Units
    agent_mode: AgentMode


async def _read_profile(context: ToolCallContext, _: ReadProfileIn) -> ToolOutcome:
    profile = await get_profile(context.sessions, context.actor.user_id)
    return ToolOutcome(
        reply=ProfileReply(
            time_zone=profile.time_zone,
            units=profile.units,
            agent_mode=profile.agent_mode,
        ),
        result={"read": "profile"},
    )


READ_PROFILE = CatalogTool(
    name="read_profile",
    description=(
        "The person's profile: their time zone, the units they see, and the "
        "agent mode, which says whether you may record."
    ),
    operation="GET /api/profile",
    input=ReadProfileIn,
    run=_read_profile,
    writes=False,
)


# --- record_entry -------------------------------------------------------------


class RecordEntryIn(ToolInput):
    """A measurement the person asked to record; T20 adds the other kinds."""

    kind: MeasurementKind
    local_date: date
    local_time: time | None = None
    # Leave both out when the person gave no number: unknown, never 0.
    value: Decimal | None = None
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
        Quantity(body.value, body.unit)
        if body.value is not None and body.unit is not None
        else None
    )
    recorded = await record_measurement(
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


RECORD_ENTRY = CatalogTool(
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
)

# Tool modules build on the types above, so they are imported after them.
from koach.services.tools.agent_instructions import (  # noqa: E402
    INSTRUCTION_TOOLS,
)
from koach.services.tools.goals import GOAL_TOOLS  # noqa: E402
from koach.services.tools.progress import PROGRESS_TOOLS  # noqa: E402
from koach.services.tools.seasons import SEASON_TOOLS  # noqa: E402
from koach.services.tools.templates import TEMPLATE_TOOLS  # noqa: E402
from koach.services.tools.training import TRAINING_TOOLS  # noqa: E402

CATALOG: dict[str, CatalogTool] = {
    tool.name: tool
    for tool in (
        READ_PROFILE,
        RECORD_ENTRY,
        *SEASON_TOOLS,
        *PROGRESS_TOOLS,
        *INSTRUCTION_TOOLS,
        *GOAL_TOOLS,
        *TRAINING_TOOLS,
        *TEMPLATE_TOOLS,
    )
}

PERSON_ONLY: dict[str, str] = {
    # API keys are credentials: no agent creates, lists or revokes one (T21).
    "GET /api/api-keys": "credential",
    "POST /api/api-keys": "credential",
    "DELETE /api/api-keys/{key_id}": "credential",
    # Instructions and skills are text later Turns follow (T30, TDD 8b).
    "PUT /api/agent/instructions": "agent instructions",
    "POST /api/agent/skills": "agent instructions",
    "PATCH /api/agent/skills/{skill_id}": "agent instructions",
    "DELETE /api/agent/skills/{skill_id}": "agent instructions",
}
"""Operations no agent reaches, in any mode, and why (ADR 0008, TDD 8).

They have no catalog tool, and the MCP server refuses any that does. T28 owns
the rest of this list and its two-way check in `tests/unit/test_catalog.py`;
each ticket adds one line per operation it puts here.
"""


# --- running a tool -----------------------------------------------------------


def _failure(error: Exception) -> dict[str, Any]:
    # Codes only: an exception's text can carry input values.
    if isinstance(error, AppError):
        return {"error": error.code}
    if isinstance(error, ConflictError):
        return {"error": "conflict"}
    return {"error": "internal_error"}


async def _saved(
    session: AsyncSession, user_id: UUID, turn_id: UUID, position: int
) -> ToolCall | None:
    return await session.scalar(
        select(ToolCall).where(
            ToolCall.user_id == user_id,
            ToolCall.turn_id == turn_id,
            ToolCall.position == position,
            ToolCall.deleted_at.is_(None),
        )
    )


def _from_row(row: ToolCall) -> ToolCallResult:
    result = row.result or {}
    return ToolCallResult(
        position=row.position,
        tool=row.tool,
        status=row.status,
        reply=result,
        result=result,
        entry_id=row.entry_id,
    )


def _row(
    actor: Actor,
    turn_id: UUID,
    position: int,
    tool: str,
    arguments: dict[str, Any] | None,
    status: ToolStatus,
    result: dict[str, Any],
    entry_id: UUID | None = None,
    usual_meal_id: UUID | None = None,
    reply: dict[str, Any] | str | None = None,
) -> ToolCall:
    return ToolCall(
        id=uuid.uuid5(turn_id, f"tool-call/{position}"),
        user_id=actor.user_id,
        turn_id=turn_id,
        position=position,
        tool=tool,
        arguments=arguments,
        result=result,
        entry_id=entry_id,
        usual_meal_id=usual_meal_id,
        status=status,
        reply=reply,
    )


async def _save_failed(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    turn_id: UUID,
    position: int,
    tool: str,
    arguments: dict[str, Any] | None,
    error: Exception,
) -> ToolCallResult:
    result = _failure(error)
    async with unit_of_work(actor, sessions) as session:
        if (saved := await _saved(session, actor.user_id, turn_id, position)) is None:
            session.add(
                _row(actor, turn_id, position, tool, arguments, "failed", result)
            )
        else:
            return _from_row(saved)
    return ToolCallResult(position, tool, "failed", result, result)


async def call_tool(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    turn_id: UUID,
    position: int,
    name: str,
    arguments: dict[str, Any],
    catalog: dict[str, CatalogTool] = CATALOG,
    client_id: UUID | None = None,
) -> ToolCallResult:
    """Run catalog tool `name` as call `position` of agent Turn `turn_id`.

    Refusals and failures are saved as a `failed` tool call and returned, not
    raised, so the agent can say what happened; only a tool that does not
    exist raises.
    """
    tool = catalog.get(name)
    if tool is None:
        raise UnknownToolError(name)
    try:
        parsed = tool.input.model_validate(arguments)
    except ValidationError as error:
        # Saved with no arguments: they did not fit, so they are not references.
        return await _save_failed(
            sessions, actor, turn_id, position, name, None, ToolInputError(str(error))
        )
    stored_arguments = parsed.model_dump(mode="json")
    try:
        if tool.writes:
            return await _write(
                sessions,
                actor,
                turn_id,
                position,
                tool,
                parsed,
                stored_arguments,
                client_id,
            )
        return await _read(
            sessions, actor, turn_id, position, tool, parsed, stored_arguments
        )
    except Exception as error:
        if not isinstance(error, AppError | ConflictError):
            # The type only: an error's text can carry what was asked.
            log.warning("tool_call_failed", tool=name, error=type(error).__name__)
        return await _save_failed(
            sessions, actor, turn_id, position, name, stored_arguments, error
        )


async def _read(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    turn_id: UUID,
    position: int,
    tool: CatalogTool,
    parsed: ToolInput,
    arguments: dict[str, Any],
) -> ToolCallResult:
    async with sessions() as session:
        if (
            saved := await _saved(session, actor.user_id, turn_id, position)
        ) is not None:
            return _from_row(saved)
    outcome = await tool.run(
        ToolCallContext(sessions, actor, turn_id, position), parsed
    )
    done = _done(position, tool.name, outcome)
    async with unit_of_work(actor, sessions) as session:
        session.add(
            _row(
                actor,
                turn_id,
                position,
                tool.name,
                arguments,
                "done",
                outcome.result,
                reply=kept_reply(done.reply),
            )
        )
    return done


async def _write(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    turn_id: UUID,
    position: int,
    tool: CatalogTool,
    parsed: ToolInput,
    arguments: dict[str, Any],
    client_id: UUID | None = None,
) -> ToolCallResult:
    async with unit_of_work(actor, sessions) as session:
        # The mode first: held FOR SHARE, so a change waits for this write.
        if await mode_for_write(session, actor.user_id) == "read_only":
            raise AgentModeReadOnlyError()
        if (
            saved := await _saved(session, actor.user_id, turn_id, position)
        ) is not None:
            return _from_row(saved)
        joined = async_sessionmaker(
            bind=await session.connection(),
            join_transaction_mode="create_savepoint",
            expire_on_commit=False,
        )
        outcome = await tool.run(
            ToolCallContext(joined, actor, turn_id, position, client_id), parsed
        )
        session.add(
            _row(
                actor,
                turn_id,
                position,
                tool.name,
                arguments,
                "done",
                outcome.result,
                outcome.entry_id,
                outcome.usual_meal_id,
            )
        )
    return _done(position, tool.name, outcome)


def _done(position: int, name: str, outcome: ToolOutcome) -> ToolCallResult:
    return ToolCallResult(
        position=position,
        tool=name,
        status="done",
        reply=outcome.reply.model_dump(mode="json"),
        result=outcome.result,
        entry_id=outcome.entry_id,
    )
