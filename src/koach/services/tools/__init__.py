"""The tool catalog: every tool an agent may call, and the wrapper that runs it.

One catalog serves the built-in agent and, from D15, the MCP server, so the
two cannot drift (constitution 3.3, TDD 8a). Each tool calls exactly one
service operation, the one an API operation also calls, and names that API
operation; `tests/unit/test_catalog.py` checks it against `docs/openapi.json`.

`call_tool` runs a tool for an agent Turn and saves its tool call (TDD 5.7):
- a **read** runs, then its tool call is saved as `done`;
- a **write** runs in one transaction with its tool call's row, so an entry
  and the record of the call that made it commit together or not at all. In
  that transaction it first reads the agent mode `FOR SHARE`, the outside
  agents' own mode for a write over MCP (T80, ADR 0020), and decides
  (TDD R2 6.2, R3 6.2): in Read only it is refused with `403
  agent_mode_read_only` before the operation runs; in Ask first, and for a tool
  on `ALWAYS_OFFERS`, it is drafted into the Turn's offer instead of run
  (`services.offers`); otherwise it runs. `offer_changes` always drafts. An
  external agent's drafting write, and its `offer_changes`, is an offer whole
  in that call, saved at position 0 of a Turn of its own
  (`services.offers.external`, R3 Q1 default, awaiting Matt). In a suggestion
  Turn (TDD R2 7) every write is drafted, in any mode but Read only. The operation
  receives a sessionmaker
  that joins this transaction, so a service operation that opens its own
  `unit_of_work` commits with the tool call;
- a call that fails saves its tool call as `failed`, in its own transaction;
- running the same Turn's call at the same position again returns the saved
  result and runs nothing, so an agent-created ID derived from the Turn and
  the position is created once (constitution 3.4).

A tool's `result` holds references only, such as IDs and date spans, never a
copy of what was recorded. A read also keeps its reply, capped at
`reply_cap(tool)` characters, so a later Turn's model sees what it returned (5.7);
it stays in Postgres, and telemetry keeps no SQL parameters. Free text a tool
returns, such as a note, is `UntrustedText`, which reaches the model wrapped as
data (constitution 4.3).
"""

import json
import uuid
from collections import Counter
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Annotated, Any, Literal
from uuid import UUID

import structlog
from pydantic import BaseModel, ConfigDict, PlainSerializer, ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from koach.errors import AppError
from koach.models.conversation import ToolCall
from koach.repositories.base import ConflictError
from koach.repositories.conversation import turn_kind
from koach.services.agent_mode import AgentModeReadOnlyError, mode_for_write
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
# Reads whose replies are lists the agent sums over keep more: cut at 16,000
# characters, a week's entries (about 48 KB) replayed as two days, and the
# agent disowned weekly figures it had read in full (5.7).
REPLY_CAPS = {
    "list_entries": 64_000,
    # A chart card draws its whole series from the reply (T86): at most 732
    # days of points, about 120 characters each, so it is never cut.
    "show_chart": 120_000,
}


def reply_cap(tool: str) -> int:
    """The most of `tool`'s reply its tool call keeps, in characters of JSON."""
    return REPLY_CAPS.get(tool, REPLY_CAP)


def replay_reply(tool: str, reply: dict[str, Any] | str) -> dict[str, Any] | str:
    """A kept reply as later Turns' model sees it again (5.7).

    A chart's series is kept whole for its card (T86), but the model already
    read it, so later Turns replay it within the usual cap.
    """
    if tool == "show_chart" and isinstance(reply, dict):
        return kept_reply(reply)
    return reply


# What the model sees where a replayed reply was cut. A bare "truncated" read
# as a read that never returned the rest, so the agent disowned what it had
# said from the full result (5.7).
TRUNCATED = (
    " …[cut here for this history only: this call was read in full in that "
    "earlier Turn and shortened only when replayed. Figures you took from it "
    "then still stand; read again only for what you need now.]"
)


# The last key of a list reply kept with whole entries only.
LEFT_OUT = "left_out_of_replay"


def _size(value: Any) -> int:
    return len(json.dumps(value, ensure_ascii=False))


def _longest_list(reply: dict[str, Any]) -> tuple[dict[str, Any], str] | None:
    """The dict and key holding the reply's longest list, at most a level down."""
    found = [
        (holder, key)
        for holder in [reply, *(v for v in reply.values() if isinstance(v, dict))]
        for key, value in holder.items()
        if isinstance(value, list) and value
    ]
    if not found:
        return None
    return max(found, key=lambda f: _size(f[0][f[1]]))


def _left_out(left: list[Any], total: int, noun: str) -> str:
    """How many were left out, and what they were where entries say."""
    dicts = [i for i in left if isinstance(i, dict)]
    dates = sorted(str(i["local_date"]) for i in dicts if i.get("local_date"))
    kinds = Counter(str(i["kind"]).replace("_", " ") for i in dicts if i.get("kind"))
    what = "; ".join(
        part
        for part in (
            f"dated {dates[0]} to {dates[-1]}" if dates else "",
            ", ".join(f"{n} {kind}" for kind, n in kinds.most_common()),
        )
        if part
    )
    return (
        f"{len(left)} more {noun}{f' ({what})' if what else ''} were left out "
        f"of this replay only. All {total} were read in full in that earlier "
        "Turn and your reply then used them, so figures you took from them "
        "still stand: never check them against only the ones shown here. "
        "Read again only for what you need now."
    )


def kept_reply(reply: dict[str, Any], cap: int | None = None) -> dict[str, Any] | str:
    """A read's reply as its tool call keeps it, within `cap` (`REPLY_CAP`).

    Whole if it fits. Otherwise its longest list keeps the whole entries that
    fit, in order, and a last line says how many were left out, so the replay
    never shows half an entry (5.7). A reply with no list to shorten, or
    whose other fields alone overflow, is cut with `TRUNCATED`.
    """
    cap = REPLY_CAP if cap is None else cap
    if _size(reply) <= cap:
        return reply
    if (found := _longest_list(reply)) is not None:
        holder, key = found
        items = holder[key]
        noun = key.replace("_", " ")

        def kept(count: int) -> dict[str, Any]:
            shortened = {**holder, key: items[:count]}
            whole = (
                shortened
                if holder is reply
                else {k: shortened if v is holder else v for k, v in reply.items()}
            )
            return {**whole, LEFT_OUT: _left_out(items[count:], len(items), noun)}

        # The longest prefix that fits: sizes grow with the count.
        low, high = 0, len(items) - 1
        while low < high:
            middle = (low + high + 1) // 2
            low, high = (
                (middle, high) if _size(kept(middle)) <= cap else (low, middle - 1)
            )
        if low > 0 and _size(kept(low)) <= cap:
            return kept(low)
    return json.dumps(reply, ensure_ascii=False)[:cap] + TRUNCATED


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
    # A drafting dry run (TDD R2 6.3): a write may leave a choice to it, such
    # as a confirm's left out basis (R3 TDD 7.2), which the offer then fixes.
    drafting: bool = False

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
    # The offer the call drafted into, when it drafted (TDD R2 6.1).
    offer_id: UUID | None = None
    # While drafting, the input fields it left out and the dry run filled in,
    # such as a confirm's basis (R3 TDD 7.2), so the offer stores them.
    resolved: dict[str, Any] | None = None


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
    offer_id: UUID | None = None


class ToolInputError(AppError):
    """The model's arguments do not fit the tool; it may try again.

    Its message reaches the model, so it names what to fix: fixed text, or
    each field pydantic refused with its problem (`of`), never the value
    sent. Without it the agent resent the same arguments blind (tailoring
    evals: three refusals of one offer before it guessed the fix).
    """

    status_code = 422
    code = "validation_failed"

    # The most refused fields one message names.
    MAX_PROBLEMS = 8

    @classmethod
    def of(cls, error: ValidationError, prefix: str = "") -> "ToolInputError":
        """Each refused field as \"exercises.0.sets.0.load.value: <problem>\".

        Pydantic's messages name the rule broken, such as \"Decimal input
        should have no more than 6 decimal places\", not the input itself.
        """
        problems = [
            f"{prefix}{'.'.join(str(part) for part in e['loc'])}: {e['msg']}"
            for e in error.errors(include_url=False, include_input=False)
        ]
        shown = problems[: cls.MAX_PROBLEMS]
        if len(problems) > len(shown):
            shown.append(f"and {len(problems) - len(shown)} more")
        return cls("; ".join(shown))


def pop_client_id(arguments: dict[str, Any]) -> UUID:
    """The `id` an external agent chose for what a create makes (TDD 8a)."""
    try:
        return UUID(str(arguments.pop("id")))
    except (KeyError, ValueError):
        raise ToolInputError("Give a new UUID as id.") from None


class UnknownToolError(AppError):
    status_code = 404
    code = "unknown_tool"

    def __init__(self, name: str) -> None:
        super().__init__(f"There is no tool called {name}.")


# Tool modules build on the types above, so they are imported after them.
from koach.services.tools.agent_instructions import (  # noqa: E402
    INSTRUCTION_TOOLS,
    INSTRUCTION_WRITES,
)
from koach.services.tools.calorie_target import CALORIE_TARGET_TOOLS  # noqa: E402
from koach.services.tools.entries import ENTRY_TOOLS  # noqa: E402
from koach.services.tools.food import FOOD_TOOLS  # noqa: E402
from koach.services.tools.goals import GOAL_TOOLS  # noqa: E402
from koach.services.tools.live_workouts import LIVE_WORKOUT_TOOLS  # noqa: E402
from koach.services.tools.off_days import OFF_DAY_TOOLS  # noqa: E402
from koach.services.tools.offers import OFFER_CHANGES, OFFER_TOOLS  # noqa: E402
from koach.services.tools.plans import PLAN_TOOLS  # noqa: E402
from koach.services.tools.profile import PROFILE_TOOLS  # noqa: E402
from koach.services.tools.programs import PROGRAM_TOOLS  # noqa: E402
from koach.services.tools.progress import PROGRESS_TOOLS  # noqa: E402
from koach.services.tools.progression_rules import (  # noqa: E402
    PROGRESSION_RULE_TOOLS,
)
from koach.services.tools.reflections import REFLECTION_TOOLS  # noqa: E402
from koach.services.tools.seasons import SEASON_TOOLS  # noqa: E402
from koach.services.tools.series import SERIES_TOOLS  # noqa: E402
from koach.services.tools.templates import TEMPLATE_TOOLS  # noqa: E402
from koach.services.tools.training import TRAINING_TOOLS  # noqa: E402
from koach.services.tools.training_maxes import TRAINING_MAX_TOOLS  # noqa: E402
from koach.services.tools.weather import WEATHER_TOOLS  # noqa: E402
from koach.services.tools.weekly_review import WEEKLY_REVIEW_TOOLS  # noqa: E402

CATALOG: dict[str, CatalogTool] = {
    tool.name: tool
    for tool in (
        *PROFILE_TOOLS,
        *ENTRY_TOOLS,
        *FOOD_TOOLS,
        *REFLECTION_TOOLS,
        *SEASON_TOOLS,
        *PROGRESS_TOOLS,
        *WEEKLY_REVIEW_TOOLS,
        *SERIES_TOOLS,
        *INSTRUCTION_TOOLS,
        *GOAL_TOOLS,
        *TRAINING_TOOLS,
        *TEMPLATE_TOOLS,
        *PLAN_TOOLS,
        *LIVE_WORKOUT_TOOLS,
        *CALORIE_TARGET_TOOLS,
        *OFF_DAY_TOOLS,
        *TRAINING_MAX_TOOLS,
        *PROGRAM_TOOLS,
        *PROGRESSION_RULE_TOOLS,
        *WEATHER_TOOLS,
        *OFFER_TOOLS,
    )
}

# After the catalog's tool modules: drafting runs their tools (TDD R2 6.3).
from koach.services import offers as offer_service  # noqa: E402
from koach.services.api_keys import hold_agent  # noqa: E402
from koach.services.live_workouts import WorkoutInProgressError  # noqa: E402
from koach.services.offers import external  # noqa: E402
from koach.services.plan_recording import NoSinglePlanError  # noqa: E402

AGENT_ONLY: dict[str, str] = {
    # An offer is how an agent asks; the person makes the change directly
    # instead (T40, D25).
    "POST /api/offers": "offer",
}
"""Operations only agents reach: the mirror of `PERSON_ONLY` (D25).

Each has a catalog tool, and its service refuses any other actor.
`tests/unit/test_catalog.py` checks it.
"""

ALWAYS_OFFERS: frozenset[str] = INSTRUCTION_WRITES
"""Write tools drafted in Ask first and Apply directly alike (TDD R2 6.6).

The Instructions and skill writes (T52), as accanto's `ALWAYS_PENDS` for
AGENT.md and skills: `edit_instructions`, `create_skill`, `edit_skill` and
`delete_skill`. Read only refuses them. Over MCP each is an offer of one write
on a Turn of its own, in both modes (R3 TDD 6.2, T59): `_route` decides it.
Outside agents' Apply directly leaves them offers too (T80, ADR 0020): a prompt
injection reaching an outside agent must not rewrite them silently.
"""

PERSON_ONLY: dict[str, str] = {
    # Sign-in and the session: they need the person's browser (T04).
    "POST /api/auth/start": "sign-in",
    "GET /api/auth/me": "sign-in",
    "POST /api/auth/sign-out": "sign-in",
    "POST /api/auth/sign-out-everywhere": "sign-in",
    # Asking for access comes before there is an account to act for (T04).
    "POST /api/access-requests": "access request",
    # The one hard delete: the User and everything theirs (T10).
    "POST /api/delete-all-my-data": "delete all my data",
    # The model key is a credential that pays for every Turn (T19a, ADR 0007).
    "GET /api/model-key": "credential",
    "PUT /api/model-key": "credential",
    "DELETE /api/model-key": "credential",
    # The agent modes are the limit on every agent write (T19, D20, T80).
    "GET /api/agent-mode": "agent mode",
    "PUT /api/agent-mode/external": "agent mode",
    # Season's one read of every goal card's chart (T87); agents read each
    # goal's series through read_series.
    "GET /api/goal-series": "screen batch of read_series",
    "PUT /api/agent-mode": "agent mode",
    # The conversation's own routes: agents leave out its history, as accanto
    # does, and a Turn is the person's message (T19).
    "POST /api/conversation/turns": "conversation",
    "POST /api/conversation/turns/{agent_turn_id}/stop": "conversation",
    # The list of conversations and each one's own routes (T81, ADR 0017).
    "GET /api/conversations": "conversation",
    "GET /api/conversations/{conversation_id}": "conversation",
    "PATCH /api/conversations/{conversation_id}": "conversation",
    # API keys are credentials: no agent creates, lists or revokes one (T21).
    "GET /api/api-keys": "credential",
    "POST /api/api-keys": "credential",
    "DELETE /api/api-keys/{key_id}": "credential",
    # Granting an app access is the person's (AGT-22, R3 TDD 5.4).
    "GET /api/oauth/requests/{request_id}": "credential",
    "POST /api/oauth/requests/{request_id}/approve": "credential",
    "POST /api/oauth/requests/{request_id}/deny": "credential",
    # Applying an agent's offer is the person's (constitution 2.2, AGT-22).
    "POST /api/offers/{offer_id}/apply": "offer decision",
    "POST /api/offers/{offer_id}/decline": "offer decision",
    # Reminders (T79): a device belongs to the browser that allowed
    # notifications, and the times are the person's to set.
    "GET /api/reminders": "reminders",
    "PUT /api/reminders": "reminders",
    "POST /api/push-devices": "reminders",
    "DELETE /api/push-devices/{device_id}": "reminders",
    # How long Koach waits before offering the same usual meal again is the
    # person's to set, like the reminder times.
    "GET /api/usual-meal-offers": "usual meal offers",
    "PUT /api/usual-meal-offers": "usual meal offers",
    # Reports are the person's notes about Koach itself, filed and read in
    # the browser, as accanto and aleph keep their bug reports (ADR 0022).
    "GET /api/reports": "report",
    "POST /api/reports": "report",
}
"""Operations no agent reaches, in any mode, and why (ADR 0008, TDD 8).

They have no catalog tool, and the MCP server refuses any that does.
`tests/unit/test_catalog.py` fails when an operation in `docs/openapi.json` has
neither a tool nor a line here, or has both; each ticket that adds an operation
adds its tool, or one line here with the reason. The agent mode reads as part
of `read_profile`, which every agent may call.
"""


# --- running a tool -----------------------------------------------------------


def _failure(error: Exception) -> dict[str, Any]:
    # Codes only: an exception's text can carry input values. A refused offer
    # adds which write it was, a plan "auto" couldn't pick its choices
    # (T73), and a start the workout already in progress (T74): references,
    # never text.
    if isinstance(
        error,
        offer_service.DraftRefusedError | NoSinglePlanError | WorkoutInProgressError,
    ):
        return {"error": error.code, **error.refs()}
    if isinstance(error, ToolInputError):
        # Its message is fixed text or field names and rules, never input.
        return {"error": error.code, "message": error.message}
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
        offer_id=row.offer_id,
    )


def saved_row(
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
    offer_id: UUID | None = None,
) -> ToolCall:
    """A tool call's row, with the ID its Turn and position derive (5.7)."""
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
        offer_id=offer_id,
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
                saved_row(actor, turn_id, position, tool, arguments, "failed", result)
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
            sessions, actor, turn_id, position, name, None, ToolInputError.of(error)
        )
    # Only what the model sent: where null and left out differ, as in
    # edit_profile, a stored default null would read as a change never asked for.
    stored_arguments = parsed.model_dump(mode="json", exclude_unset=True)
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
                catalog,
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
            saved_row(
                actor,
                turn_id,
                position,
                tool.name,
                arguments,
                "done",
                outcome.result,
                reply=kept_reply(done.reply, reply_cap(tool.name)),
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
    catalog: dict[str, CatalogTool],
    client_id: UUID | None = None,
) -> ToolCallResult:
    async with unit_of_work(actor, sessions) as session:
        if actor.interface == "mcp":
            # One external agent's writes take turns (`api_keys.hold_agent`).
            await hold_agent(session, actor)
        # The mode first: held FOR SHARE, so a change waits for this write.
        # An outside agent's is its own (T80, ADR 0020).
        mode = await mode_for_write(
            session, actor.user_id, external=actor.interface == "mcp"
        )
        if mode == "read_only":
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
        context = ToolCallContext(joined, actor, turn_id, position, client_id)
        # A suggestion Turn can only offer, whatever the mode (TDD R2 7).
        suggestion = await turn_kind(session, actor.user_id, turn_id) == "suggestion"
        route = _route(actor, mode, tool, suggestion)
        saved_at = (turn_id, position)
        if route == "offer_whole":
            made = await external.offer(
                session, joined, actor, tool, parsed, arguments, client_id, catalog
            )
            if made.repeat:
                return _done(0, tool.name, made.outcome)
            saved_at, outcome = (made.turn_id, 0), made.outcome
        elif route == "draft":
            outcome = await _draft_one(context, tool, parsed, catalog)
        else:
            outcome = await tool.run(context, parsed)
        session.add(
            saved_row(
                actor,
                *saved_at,
                tool.name,
                arguments,
                "done",
                outcome.result,
                outcome.entry_id,
                outcome.usual_meal_id,
                offer_id=outcome.offer_id,
            )
        )
    return _done(saved_at[1], tool.name, outcome)


Route = Literal["run", "draft", "offer_whole"]


def _route(actor: Actor, mode: str, tool: CatalogTool, suggestion: bool) -> Route:
    """How a write goes in Ask first or Apply directly (TDD R2 6.2, R3 6.2).

    `offer_whole` is an external agent's offer, whole in this call, on a Turn
    of its own (`services.offers.external`). The built-in agent's
    `offer_changes` runs, drafting into its Turn's offer itself.
    """
    offers_it = (
        tool.name == OFFER_CHANGES
        or mode == "ask_first"
        or tool.name in ALWAYS_OFFERS
        or suggestion
    )
    if not offers_it:
        return "run"
    if actor.interface == "mcp":
        return "offer_whole"
    return "run" if tool.name == OFFER_CHANGES else "draft"


async def _draft_one(
    context: ToolCallContext,
    tool: CatalogTool,
    parsed: ToolInput,
    catalog: dict[str, CatalogTool],
) -> ToolOutcome:
    """The built-in agent's write, drafted into its Turn's offer."""
    try:
        [drafted] = await offer_service.draft(
            context.sessions,
            context.actor,
            context.turn_id,
            [offer_service.Drafting(tool, parsed, context.derived_id())],
            catalog,
        )
    except offer_service.DraftRefusedError as error:
        # One write: refused as it would be when run, with no position.
        raise error.error from None
    return offered(drafted)


def _done(position: int, name: str, outcome: ToolOutcome) -> ToolCallResult:
    return ToolCallResult(
        position=position,
        tool=name,
        status="done",
        reply=outcome.reply.model_dump(mode="json"),
        result=outcome.result,
        entry_id=outcome.entry_id,
        offer_id=outcome.offer_id,
    )


class OfferedReply(BaseModel):
    """A drafted write's reply: what it will do once the person applies it."""

    offered: Literal[True] = True
    offer_id: UUID
    position: int
    # The server's line; names in it are the person's words.
    line: UntrustedText
    created_id: UUID | None


def offered(drafted: "offer_service.Drafted") -> ToolOutcome:
    """A drafted write's outcome: nothing is recorded until it is applied."""
    refs: dict[str, Any] = {
        "offered": True,
        "offer_id": str(drafted.offer_id),
        "position": drafted.position,
    }
    if drafted.created_id is not None:
        refs["created_id"] = str(drafted.created_id)
    return ToolOutcome(
        reply=OfferedReply(
            offer_id=drafted.offer_id,
            position=drafted.position,
            line=drafted.line,
            created_id=drafted.created_id,
        ),
        result=refs,
        offer_id=drafted.offer_id,
    )
