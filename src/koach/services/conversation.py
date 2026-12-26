"""The conversation: the person's Turns and the built-in agent's replies.

Implements TDD 5.7 and ADR 0004 (as amended 2026-11-29):

- **Starting.** `start_reply` saves the person's Turn and a `running` agent
  Turn in one transaction, then runs the reply in a task of its own. Every
  refusal comes before that, as an ordinary error: one reply at a time per
  User (a partial unique index), the Box's cap on concurrent replies, a
  missing model key.
- **The reply outlives the request.** The stream only follows the task, so a
  phone that drops the connection stops nothing: the reply finishes, saves
  its text, and the conversation shows it on reload.
- **Resending** the person's Turn with the same ID returns a `done` reply
  without running the agent, refuses while one runs, and after a `failed`
  reply starts a new one that is given the failed reply's tool calls.
- **Failing.** A reply that errors or passes `REPLY_TIMEOUT` is saved as
  `failed`. Shutdown cancels the replies still running and saves them as
  `failed`; uvicorn runs it only once open streams end, so a reply whose
  stream is still open finishes first unless uvicorn's graceful-shutdown
  timeout cuts it short. One
  still `running` past the timeout after a hard crash reads as failed, and the
  next start marks it so in its own transaction.

Up to four photos of anything come with the person's Turn, already re-encoded
by `services.photos`. They are passed to the model and held only in memory for
that reply: the Turn records `photo_count`, never a photo (AGT-6, PRIV-4). A
clarifying question is the agent's output tool, so asking ends the reply; the
question is saved as its tool call and the answer is the next Turn (5.7).

The model sees the current Turn and the conversation of the last 24 hours, at
most `HISTORY_TURNS` Turns (D7). Conversation text never reaches logs or
traces (constitution 8.2): log lines here carry IDs and error codes only.

pydantic-ai and the agent are imported only when a reply runs, so the app's
startup path never loads them.
"""

import asyncio
import itertools
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any
from uuid import UUID

import structlog
from pydantic import SecretStr, ValidationError
from sqlalchemy import select
from sqlalchemy import text as sql
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from koach.domain.conversations import REPLY_TIMEOUT, STALE_AFTER
from koach.domain.dates import sent_line
from koach.domain.prompt_blocks import Starter
from koach.dtos.series import SeriesOut
from koach.errors import AppError, NotFoundError
from koach.models.conversation import ToolCall, Turn, TurnStatus
from koach.models.offers import Offer
from koach.repositories.base import ConflictError
from koach.repositories.conversation import (
    ToolCallRepository,
    TurnRepository,
    recent,
    shown,
)
from koach.services import conversations, offers
from koach.services.agent_instructions import get_instructions
from koach.services.agent_skills import enabled_skills
from koach.services.api_keys import agent_names
from koach.services.model_keys import key_for
from koach.services.photos import MEDIA_TYPE
from koach.services.profile import get_profile, require_person_in_browser
from koach.services.tools import (
    CATALOG,
    LEFT_OUT,
    TRUNCATED,
    CatalogTool,
    ToolCallResult,
    call_tool,
    replay_reply,
)
from koach.services.tools.clarify import question_of
from koach.services.unit_of_work import Actor, unit_of_work

if TYPE_CHECKING:
    from pydantic_ai.messages import ModelMessage
    from pydantic_ai.models import Model

log = structlog.get_logger(__name__)

AGENT_ID = "koach"
HEARTBEAT_SECONDS = 15.0
# Replies running at once on this process, which is the whole Box.
MAX_CONCURRENT_REPLIES = 8
HISTORY_TURNS = 10
# Photos one Turn may carry, of anything (T81).
MAX_PHOTOS = 4


def photo_gone(count: int) -> str:
    """What an earlier Turn's photos read as: Koach never kept them (AGT-6)."""
    if count == 1:
        return "(A photo was sent with this message; it was not kept.)"
    return f"({count} photos were sent with this message; they were not kept.)"


MAX_MODEL_REQUESTS = 10
MAX_TOOL_CALLS = 20
# What a call past MAX_TOOL_CALLS answers, without running or being saved.
TOOL_CALL_LIMIT_REPLY = {
    "error": "tool_call_limit",
    "message": f"This reply has made its {MAX_TOOL_CALLS} tool calls, so this "
    "call did not run. Make no more tool calls. Tell the person what you did and "
    "exactly what is left for them to send again.",
}


class ReplyRunningError(AppError):
    status_code = 409
    code = "reply_running"

    def __init__(self) -> None:
        super().__init__("Koach is still answering. Wait for that reply first.")


class AgentBusyError(AppError):
    status_code = 503
    code = "agent_busy"

    def __init__(self) -> None:
        super().__init__("Koach is busy right now. Send it again in a moment.")


class ModelKeyMissingError(AppError):
    status_code = 409
    code = "model_key_required"

    def __init__(self) -> None:
        super().__init__("Add your OpenRouter key in You to use Koach.")


# --- the replies running on this process --------------------------------------


@dataclass
class _Reply:
    """One running reply: the events it has published, for its stream to follow."""

    agent_turn_id: UUID
    user_id: UUID | None = None
    events: list[dict[str, Any]] = field(default_factory=list)
    # Stop was pressed: the words so far are the reply (T81).
    stopped: bool = False
    # The reply's words as they streamed.
    streamed: str = ""
    # Its outcome is being saved: too late to stop, and a cancel would lose it.
    saving: bool = False
    finished: bool = False
    changed: asyncio.Condition = field(default_factory=asyncio.Condition)
    task: asyncio.Task[None] | None = None

    async def publish(self, event: dict[str, Any], *, final: bool = False) -> None:
        async with self.changed:
            if event.get("type") == "text":
                self.streamed += event["delta"]
            self.events.append(event)
            self.finished = self.finished or final
            self.changed.notify_all()


_running: dict[UUID, _Reply] = {}


def running() -> bool:
    """Whether any agent Turn runs on this process."""
    return bool(_running)


# Slots taken by replies being started, so the cap holds across the awaits
# between the check and `_running` (constitution 3.4 holds per User through
# the database; this cap is the Box's own, in memory).
_starting = 0


async def follow(reply: "_Reply") -> AsyncIterator[dict[str, Any] | None]:
    """The reply's events from the first, then None every heartbeat while idle.

    Stops after the terminal event. Cancelling it, as a dropped connection
    does, leaves the reply running.
    """
    index = 0
    while True:
        async with reply.changed:
            if index >= len(reply.events) and not reply.finished:
                try:
                    async with asyncio.timeout(HEARTBEAT_SECONDS):
                        await reply.changed.wait()
                except TimeoutError:
                    pass
            fresh = reply.events[index:]
            index = len(reply.events)
            finished = reply.finished
        if not fresh and not finished:
            yield None
        for event in fresh:
            yield event
        if finished:
            return


async def shutdown_replies() -> None:
    """Cancel every running reply; each saves itself as `failed` first."""
    from koach.services import suggestion_runs

    await suggestion_runs.stop_kicks()
    tasks = [r.task for r in list(_running.values()) if r.task is not None]
    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)


# --- reading ------------------------------------------------------------------


@dataclass(frozen=True)
class TurnView:
    turn: Turn
    status: TurnStatus
    tool_calls: Sequence[ToolCall]
    # Koach, or an external agent's API key name (LOG-2); None for the person.
    agent_name: str | None
    # The Turn's offer (TDD R2 6.5); a dropped one is never shown (Q2).
    offer: "offers.OfferView | None" = None


def _status(turn: Turn, now: datetime) -> TurnStatus:
    # A reply that outlived its process reads as failed everywhere (5.7).
    if turn.status == "running" and turn.started_at < now - STALE_AFTER:
        return "failed"
    return turn.status


async def _views(
    session: AsyncSession, user_id: UUID, turns: Sequence[Turn], now: datetime
) -> list[TurnView]:
    calls = await ToolCallRepository(session, user_id).for_turns(
        [t.id for t in turns if t.author == "agent"]
    )
    by_turn: dict[UUID, list[ToolCall]] = {}
    for call in calls:
        by_turn.setdefault(call.turn_id, []).append(call)
    names = await agent_names(
        session,
        user_id,
        {t.agent_id for t in turns if t.agent_id and t.agent_id != AGENT_ID},
    )
    names[AGENT_ID] = "Koach"
    offered = await offers.for_turns(
        session, user_id, [t.id for t in turns if t.author == "agent"]
    )
    views = []
    for t in turns:
        status = _status(t, now)
        offer = offered.get(t.id)
        # A drafting offer shows only while its Turn runs; a dropped one never.
        shown = offer is not None and (
            offer.offer.status not in ("dropped", "drafting") or status == "running"
        )
        views.append(
            TurnView(
                t,
                status,
                by_turn.get(t.id, []),
                names.get(t.agent_id) if t.agent_id else None,
                offer if shown else None,
            )
        )
    return views


async def read_conversation(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    conversation_id: UUID,
    *,
    before: datetime | None = None,
    limit: int = 50,
) -> list[TurnView]:
    """One conversation's Turns, oldest first: the latest `limit`, or those before.

    The person's only (`PERSON_ONLY`): agents leave out the conversation.
    """
    require_person_in_browser(actor)
    user_id = actor.user_id
    async with sessions() as session:
        await conversations.get_conversation(session, user_id, conversation_id)
        query = (
            shown(user_id).where(Turn.conversation_id == conversation_id).limit(limit)
        )
        if before is not None:
            query = query.where(Turn.started_at < before)
        turns = list(reversed((await session.scalars(query)).all()))
        return await _views(session, user_id, turns, datetime.now(UTC))


# --- starting -----------------------------------------------------------------


@dataclass(frozen=True)
class StartedReply:
    person_turn_id: UUID
    agent_turn_id: UUID
    reply: _Reply


@dataclass(frozen=True)
class SavedReply:
    """A person's Turn whose reply is already `done`: nothing runs again."""

    person_turn_id: UUID
    agent: TurnView


def agent_actor(user_id: UUID, request_id: str | None = None) -> Actor:
    """The built-in agent writing for the User."""
    return Actor(
        user_id=user_id,
        source="agent",
        interface="agent",
        agent_id=AGENT_ID,
        request_id=request_id,
    )


async def _done_reply(
    session: AsyncSession, user_id: UUID, person_turn_id: UUID, now: datetime
) -> SavedReply | None:
    """The `done` reply to a person's Turn; refuses while a live one runs."""
    replies = await TurnRepository(session, user_id).replies_to(person_turn_id)
    for view in await _views(session, user_id, replies, now):
        if view.status == "done":
            return SavedReply(person_turn_id, view)
        if view.status == "running":
            raise ReplyRunningError()
    return None


def _resolve(key: SecretStr | None) -> "Model":
    from koach.services.models import ModelKeyRequiredError, resolve_model

    try:
        return resolve_model("built_in_agent", key)
    except ModelKeyRequiredError:
        raise ModelKeyMissingError() from None


async def start_reply(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    person_turn_id: UUID,
    text: str,
    photos: Sequence[bytes] = (),
    starter: Starter | None = None,
    conversation_id: UUID | None = None,
) -> StartedReply | SavedReply:
    """Save the person's Turn and start Koach's reply to it, or return the saved one.

    `photos` are re-encoded photos for the model, at most `MAX_PHOTOS`; only
    their count is saved. The Turn goes in `conversation_id`, made with its
    first message, or by the 2-hour rule when none is named (ADR 0017).
    Reusing a Turn's ID with other text, other photos or another conversation
    is a conflict (constitution 3.4). A Turn is the person's message, so only
    the person sends one (`PERSON_ONLY`). `starter` adds its fixed paragraph
    to this reply's instructions only (TDD R2 6.6).
    """
    require_person_in_browser(actor)
    user_id = actor.user_id
    now = datetime.now(UTC)
    words = text or None
    photo_count = len(photos)
    async with sessions() as session:
        existing = await TurnRepository(session, user_id).get(person_turn_id)
        if existing is not None and existing.author == "person":
            # Whatever its reply, a Turn's ID stands for the words, photos and
            # conversation it was first sent with.
            if (
                existing.text != words
                or existing.photo_count != photo_count
                or (
                    conversation_id is not None
                    and existing.conversation_id != conversation_id
                )
            ):
                raise ConflictError("the Turn was sent with other input")
            if saved := await _done_reply(session, user_id, person_turn_id, now):
                return saved

    global _starting
    if len(_running) + _starting >= MAX_CONCURRENT_REPLIES:
        raise AgentBusyError()
    _starting += 1
    try:
        model = _resolve(await key_for(sessions, user_id))
        agent_turn_id = uuid.uuid4()
        async with unit_of_work(actor, sessions) as session:
            turns = TurnRepository(session, user_id)
            # A reply that died with its process no longer blocks this one,
            # and what it was drafting is dropped (Q2 default).
            await turns.fail_stale(now - STALE_AFTER)
            await offers.drop_failed(session, user_id)
            existing = await turns.get(person_turn_id)
            if existing is not None and existing.author == "person":
                into = existing.conversation_id
            else:
                into = await conversations.for_person_turn(
                    session, user_id, conversation_id, words, photo_count, now
                )
            await turns.create(
                person_turn_id,
                conversation_id=into,
                author="person",
                agent_id=None,
                reply_to=None,
                text=words,
                photo_sent=photo_count > 0,
                photo_count=photo_count,
                status="done",
            )
            if saved := await _done_reply(session, user_id, person_turn_id, now):
                return saved
            if not await turns.start_reply(
                agent_turn_id, person_turn_id, AGENT_ID, into
            ):
                raise ReplyRunningError()
        reply = _Reply(agent_turn_id, user_id)
        _running[agent_turn_id] = reply
    finally:
        _starting -= 1
    agent = agent_actor(user_id, actor.request_id)
    reply.task = asyncio.create_task(
        _run(
            reply,
            sessions,
            agent,
            lambda: _converse(
                reply, sessions, agent, person_turn_id, model, photos, starter
            ),
        )
    )
    return StartedReply(person_turn_id, agent_turn_id, reply)


async def stop_reply(actor: Actor, agent_turn_id: UUID) -> bool:
    """Stop the person's reply running on this process; its words so far stand.

    The reply is saved `done` with what streamed, and a drafted offer opens
    with what it held (T81). Stopping one already ended, or another User's,
    changes nothing and returns False.
    """
    require_person_in_browser(actor)
    reply = _running.get(agent_turn_id)
    if reply is None or reply.task is None or reply.user_id != actor.user_id:
        return False
    if not reply.saving:
        reply.stopped = True
        reply.task.cancel()
    # Waits for it to save, without taking on its cancellation.
    await asyncio.wait({reply.task})
    return True


async def model_for(
    sessions: async_sessionmaker[AsyncSession], user_id: UUID
) -> "Model | None":
    """The User's model, or None without a model key."""
    try:
        return _resolve(await key_for(sessions, user_id))
    except ModelKeyMissingError:
        return None


async def start_agent_turn(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    claim: Callable[[], Awaitable[UUID | None]],
    converse: Callable[[_Reply], Awaitable[str]],
    *,
    suggestion: bool,
) -> UUID | None:
    """Start an agent Turn the server begins on its own, within the Box's cap.

    `claim` inserts the `running` Turn in its own transaction and returns its
    ID, or None when there is nothing to start. At the cap it raises
    `AgentBusyError` before claiming anything.
    """
    global _starting
    if len(_running) + _starting >= MAX_CONCURRENT_REPLIES:
        raise AgentBusyError()
    _starting += 1
    try:
        turn_id = await claim()
        if turn_id is None:
            return None
        reply = _Reply(turn_id)
        _running[turn_id] = reply
    finally:
        _starting -= 1
    reply.task = asyncio.create_task(
        _run(reply, sessions, actor, lambda: converse(reply), suggestion=suggestion)
    )
    return turn_id


# --- running ------------------------------------------------------------------


async def _finish(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    turn_id: UUID,
    status: TurnStatus,
    text: str | None,
    suggestion: bool,
) -> UUID | None:
    """Write the reply's text and status once, when it ends, and settle its offer.

    A `done` reply opens its offer; a failed one drops it, in the same
    transaction (TDD R2 6.1, Q2 default). A suggestion also ends its run, and
    one that opened no offer is hidden (TDD R2 7). Returns the opened offer.
    """
    from koach.repositories.suggestion_runs import SuggestionRunRepository

    async with unit_of_work(actor, sessions) as session:
        turns = TurnRepository(session, actor.user_id)
        await turns.finish(turn_id, status, text)
        opened = await offers.settle(session, turn_id, done=status == "done")
        if suggestion:
            if status == "done" and opened is None:
                await turns.hide(turn_id)
            elif opened is not None:
                title = await session.scalar(
                    select(Offer.title).where(Offer.id == opened)
                )
                await conversations.name_after_offer(
                    session, actor.user_id, turn_id, title
                )
            await SuggestionRunRepository(session, actor.user_id).finish_turn(
                turn_id, status
            )
        return opened


async def _run(
    reply: _Reply,
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    converse: Callable[[], Awaitable[str]],
    *,
    suggestion: bool = False,
) -> None:
    """Run one agent Turn to its end, save it, then start a waiting suggestion."""
    turn_id = reply.agent_turn_id
    text: str | None = None
    failure: str | None = None
    try:
        try:
            async with asyncio.timeout(REPLY_TIMEOUT.total_seconds()):
                text = await converse()
        except asyncio.CancelledError:
            task = asyncio.current_task()
            if not reply.stopped or task is None:
                # Shutdown: save the reply as failed before the process goes.
                failure = "reply_interrupted"
                raise
            # Stopped by the person: what streamed is the reply (T81).
            task.uncancel()
            text = reply.streamed
        except TimeoutError:
            failure = "reply_timed_out"
        except Exception as error:
            # The type only: a model error's text can quote the conversation.
            log.warning(
                "reply_failed", turn_id=str(turn_id), error=type(error).__name__
            )
            failure = "reply_failed"
    finally:
        reply.saving = True
        try:
            offer_id = await _finish(
                sessions,
                actor,
                turn_id,
                "failed" if failure else "done",
                text,
                suggestion,
            )
            await reply.publish(
                _error(failure)
                if failure
                else {
                    "type": "done",
                    "turn_id": str(turn_id),
                    "text": text or "",
                    "offer_id": str(offer_id) if offer_id else None,
                },
                final=True,
            )
        except Exception as error:
            # Saving the outcome failed too; the Turn reads as failed once stale.
            log.error(
                "reply_not_saved", turn_id=str(turn_id), error=type(error).__name__
            )
            if not reply.finished:
                await reply.publish(_error("reply_failed"), final=True)
        finally:
            _running.pop(turn_id, None)
            task = asyncio.current_task()
            if failure != "reply_interrupted" and not (task and task.cancelling()):
                # A suggestion waits for the reply running before it (TDD R2 7).
                from koach.services import suggestion_runs

                suggestion_runs.after_turn(sessions, actor.user_id)


_ERRORS = {
    "reply_failed": "Koach couldn't finish that reply. Send it again.",
    "reply_timed_out": "Koach took too long to answer. Send it again.",
    "reply_interrupted": "Koach was restarted while answering. Send it again.",
}


def _error(code: str) -> dict[str, Any]:
    return {"type": "error", "code": code, "message": _ERRORS[code]}


def skill_ref(call: ToolCallResult | ToolCall) -> str | None:
    """The skill a `load_skill` call read, from the references in its result."""
    if call.tool != "load_skill":
        return None
    skill_id = (call.result or {}).get("skill_id")
    return skill_id if isinstance(skill_id, str) else None


def chart_of(call: ToolCallResult | ToolCall) -> SeriesOut | None:
    """A `show_chart` call's series, as its reply kept it, for its chart card.

    The reply is kept whole (`reply_cap`), so a replayed Turn draws the chart
    as it was shown. A snapshot that no longer fits `SeriesOut`, or a reply
    ever cut, draws no chart rather than failing the conversation's read.
    """
    if call.tool != "show_chart" or call.status != "done":
        return None
    reply = call.reply
    if not isinstance(reply, dict) or LEFT_OUT in reply:
        return None
    try:
        return SeriesOut.model_validate(reply.get("series"))
    except ValidationError:
        return None


def tool_call_event(call: ToolCallResult | ToolCall) -> dict[str, Any]:
    """A tool call's stream event, as it runs or as it was saved."""
    return {
        "type": "tool_call",
        "position": call.position,
        "tool": call.tool,
        "status": call.status,
        "entry_id": str(call.entry_id) if call.entry_id else None,
        "skill_id": skill_ref(call),
        "offer_id": str(call.offer_id) if call.offer_id else None,
        "chart": None
        if (chart := chart_of(call)) is None
        else chart.model_dump(mode="json"),
        **question_fields(call),
    }


def offer_event(call: ToolCallResult) -> dict[str, Any] | None:
    """The `offer` event for a call that drafted, with the lines it added."""
    if call.status != "done" or call.offer_id is None:
        return None
    reply = call.reply
    drafted = reply.get("writes") or [reply]
    return {
        "type": "offer",
        "offer_id": str(call.offer_id),
        "lines": [
            {"position": w["position"], "line": _plain(w["line"])} for w in drafted
        ],
    }


def _plain(value: Any) -> str:
    # A line reaches the model wrapped as untrusted text; the card shows it plain.
    return value.get("untrusted_text", "") if isinstance(value, dict) else str(value)


def question_fields(call: ToolCallResult | ToolCall) -> dict[str, Any]:
    """A clarifying question's text and options, for its tap-to-answer card."""
    asked = question_of(call)
    return {} if asked is None else asked.model_dump(mode="json")


async def _converse(
    reply: _Reply,
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    person_turn_id: UUID,
    model: "Model",
    photos: Sequence[bytes],
    starter: Starter | None,
) -> str:
    from pydantic_ai import ToolOutput
    from pydantic_ai.messages import (
        PartDeltaEvent,
        PartStartEvent,
        TextPart,
        TextPartDelta,
    )
    from pydantic_ai.run import AgentRunResultEvent
    from pydantic_ai.usage import UsageLimits

    from koach.agents.instructions import KoachDeps
    from koach.agents.koach import koach
    from koach.domain.dates import local_date
    from koach.services.tools import clarify
    from koach.services.training_digest import training_digest

    profile = await get_profile(sessions, actor.user_id)
    person_instructions = await get_instructions(sessions, actor.user_id)
    skills = await enabled_skills(sessions, actor.user_id)
    async with sessions() as session:
        history = await history_for(
            session,
            actor.user_id,
            person_turn_id,
            reply.agent_turn_id,
            time_zone=profile.time_zone,
            photos=photos,
        )
    now = datetime.now(UTC)
    deps = KoachDeps(
        agent_mode=profile.agent_mode,
        now=now,
        time_zone=profile.time_zone,
        instructions=person_instructions.text,
        skills=tuple(skills),
        starter=starter,
        training=await training_digest(
            sessions, actor.user_id, local_date(now, profile.time_zone)
        ),
    )
    positions = itertools.count()
    tools = toolset(reply, sessions, actor, positions)
    streamed = ""
    output: object = None
    async with koach.run_stream_events(
        None,
        message_history=history,
        model=model,
        deps=deps,
        toolsets=[tools],
        # Text ends the reply, and so does asking: the answer is the next Turn.
        output_type=[
            str,
            ToolOutput(
                clarify.ClarifyingQuestion,
                name=clarify.NAME,
                description=clarify.DESCRIPTION,
            ),
        ],
        # Bounds a looping or misled model within the whole-reply timeout;
        # `toolset` caps its tool calls.
        usage_limits=UsageLimits(request_limit=MAX_MODEL_REQUESTS),
    ) as events:
        async for event in events:
            delta = None
            if isinstance(event, PartStartEvent) and isinstance(event.part, TextPart):
                delta = event.part.content
            elif isinstance(event, PartDeltaEvent) and isinstance(
                event.delta, TextPartDelta
            ):
                delta = event.delta.content_delta
            elif isinstance(event, AgentRunResultEvent):
                output = event.result.output
            if delta:
                streamed += delta
                await reply.publish({"type": "text", "delta": delta})
    if isinstance(output, clarify.ClarifyingQuestion):
        # The words so far are the reply; the question is its last tool call.
        asked = await clarify.save_question(
            sessions, actor, reply.agent_turn_id, next(positions), output
        )
        await reply.publish(tool_call_event(asked))
        return streamed
    return str(output)


# The plan writes a suggestion offers. In a suggestion Turn every write is
# drafted, never run (services/tools), so these only show the agent their
# arguments: without them it guessed the names offer_changes needs, and every
# offer was refused (tailoring spike).
SUGGESTION_DRAFTS = ("revise_planned_workout", "edit_later_weeks", "edit_template")


def toolset(
    reply: _Reply,
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    positions: "itertools.count[int]",
    *,
    offer_only: bool = False,
):
    """The catalog as pydantic-ai tools for one reply, numbered as they are called.

    `offer_only` leaves a suggestion's tools (TDD R2 7): the reads,
    `offer_changes` and `SUGGESTION_DRAFTS`, which the write wrapper drafts
    into its offer.
    """
    from pydantic_ai.tools import Tool
    from pydantic_ai.toolsets import FunctionToolset

    calls = itertools.count(1)

    def wrap(tool: CatalogTool) -> Tool[Any]:
        async def invoke(**arguments: Any) -> dict[str, Any]:
            # The cap is kept here, call by call, and not as pydantic-ai's
            # `tool_calls_limit`: that refuses a whole batch before any of it
            # runs, so a message asking for a month of weights failed every time.
            if next(calls) > MAX_TOOL_CALLS:
                return TOOL_CALL_LIMIT_REPLY
            # The step shows live while it runs, then folds into its line (T81).
            await reply.publish({"type": "tool_start", "tool": tool.name})
            call = await call_tool(
                sessions,
                actor,
                reply.agent_turn_id,
                next(positions),
                tool.name,
                arguments,
                CATALOG,
            )
            await reply.publish(tool_call_event(call))
            if (offered := offer_event(call)) is not None:
                await reply.publish(offered)
            return call.reply

        return Tool.from_schema(
            invoke,
            name=tool.name,
            description=tool.description,
            json_schema=tool.input.model_json_schema(),
            # One at a time, so positions follow the order of the calls.
            sequential=True,
        )

    from koach.services.tools.offers import OFFER_CHANGES

    return FunctionToolset(
        [
            wrap(tool)
            for tool in CATALOG.values()
            if not offer_only
            or not tool.writes
            or tool.name in (OFFER_CHANGES, *SUGGESTION_DRAFTS)
        ]
    )


# --- external agents ----------------------------------------------------------


def external_turn_id(agent_id: str, at: datetime) -> UUID:
    """An external agent's Turn for the hour `at` falls in (TDD 8a, AGT-2)."""
    hour = at.astimezone(UTC).strftime("%Y-%m-%dT%H")
    return uuid.uuid5(UUID(agent_id), f"external-turn/{hour}")


async def call_external_tool(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    name: str,
    arguments: dict[str, Any],
    client_id: UUID | None = None,
) -> ToolCallResult:
    """Run a catalog tool for an external agent, saved on its Turn for this hour.

    One Turn per key per hour of activity, so the conversation shows what the
    external agent read and recorded. Calls arrive at once, so each takes its
    position from a sequence, never from counting the Turn's calls
    (constitution 3.4). A retried create is told apart by `client_id`, not
    by its position.
    """
    assert actor.interface == "mcp" and actor.agent_id
    turn_id = external_turn_id(actor.agent_id, datetime.now(UTC))
    async with unit_of_work(actor, sessions) as session:
        await TurnRepository(session, actor.user_id).create(
            turn_id,
            # Its own conversation, named after it (ADR 0017).
            conversation_id=await conversations.for_agent(session, actor),
            author="agent",
            agent_id=actor.agent_id,
            reply_to=None,
            text=None,
            status="done",
        )
        position = await session.scalar(
            sql("SELECT nextval('external_tool_call_positions')")
        )
    assert position is not None
    called = await call_tool(
        sessions, actor, turn_id, position, name, arguments, CATALOG, client_id
    )
    if called.status == "done" and CATALOG[name].writes:
        # A session it recorded may be followed by a suggestion (TDD R2 7).
        from koach.services import suggestion_runs

        suggestion_runs.kick(sessions, actor.user_id)
    return called


# --- what the model sees ------------------------------------------------------


# How a replayed drafted write reads once the person has decided its offer.
OFFER_STATUS = {
    "open": "open: waiting for the person to apply it",
    "applied": "applied: the person applied it, so it is recorded",
    "declined": "declined: the person chose Not now, so it was never recorded",
    "refused": "refused: it could no longer apply, so it was never recorded",
}


def _replayed(
    call: ToolCall, at: datetime, offer: "offers.OfferView | None" = None
) -> dict[str, Any]:
    """A saved tool call as the model sees it again in a later run.

    A read replays what it returned, labelled with when, so the model neither
    takes it for an empty read nor for today's data (5.7). A tool call made
    before replies were kept has its references only.
    """
    replayed: dict[str, Any] = {"status": call.status, **(call.result or {})}
    if offer is not None and call.offer_id == offer.offer.id:
        # Without it a drafted write read as waiting after the person applied
        # or declined it, and the agent asked them to apply it again.
        replayed["offer_status"] = OFFER_STATUS.get(
            offer.offer.status, offer.offer.status
        )
    if call.reply is not None:
        reply = replay_reply(call.tool, call.reply)
        read_at = at.astimezone(UTC).strftime("%Y-%m-%d %H:%M UTC")
        replayed["read_at"] = f"{read_at}; may be out of date"
        if (isinstance(reply, str) and reply.endswith(TRUNCATED)) or (
            isinstance(reply, dict) and LEFT_OUT in reply
        ):
            # Said before the reply as well as at its cut: at the end of a long
            # string the marker alone did not stop the model disowning figures
            # it had read past the cut.
            replayed["shortened_for_replay"] = (
                "You read this call's full result in that Turn, and your reply "
                "then used all of it, including what is left out below. Only this "
                "replay is shortened; do not call those figures unread or wrong."
            )
        replayed["reply"] = reply
    return replayed


async def history_for(
    session: AsyncSession,
    user_id: UUID,
    person_turn_id: UUID,
    agent_turn_id: UUID,
    now: datetime | None = None,
    *,
    time_zone: str,
    photos: Sequence[bytes] = (),
) -> list["ModelMessage"]:
    """The model's messages: the conversation's Turns, then the one being answered.

    Only the conversation the person's Turn is in, at most `HISTORY_TURNS`
    Turns: what other conversations said reaches the model only through the
    log and its read tools (ADR 0017). After the person's Turn come the tool
    calls of its failed replies, so the model continues from what they already
    recorded instead of recording it again. `photos` go with the person's Turn
    being answered; an earlier Turn's photos are gone, so they read as a note
    that some were sent. Each person's Turn starts with when it was sent, in
    `time_zone`, so an old "yesterday" reads from its own day (T82).
    """
    from pydantic_ai.messages import (
        BinaryContent,
        ModelRequest,
        ModelResponse,
        TextPart,
        ToolCallPart,
        ToolReturnPart,
        UserPromptPart,
    )

    now = now or datetime.now(UTC)
    current = await TurnRepository(session, user_id).get(person_turn_id)
    if current is None:
        raise NotFoundError()
    window = (
        await session.scalars(
            recent(user_id)
            .where(
                Turn.conversation_id == current.conversation_id,
                Turn.id != agent_turn_id,
            )
            .limit(HISTORY_TURNS + 1)
        )
    ).all()
    attempts = [
        t
        for t in await TurnRepository(session, user_id).replies_to(person_turn_id)
        if t.id != agent_turn_id
    ]
    answering = {person_turn_id, *(t.id for t in attempts)}
    earlier = [t for t in reversed(window) if t.id not in answering]
    earlier = earlier[-(HISTORY_TURNS - 1) :]
    views = await _views(session, user_id, [*earlier, current, *attempts], now)

    messages: list[ModelMessage] = []
    for view in views:
        turn = view.turn
        if turn.author == "person":
            sent = sent_line(turn.started_at, time_zone)
            words = f"{sent}\n{turn.text}" if turn.text else sent
            if turn.id == person_turn_id and photos:
                content: Any = [
                    words,
                    *(BinaryContent(p, media_type=MEDIA_TYPE) for p in photos),
                ]
            elif turn.photo_count:
                content = f"{words}\n{photo_gone(turn.photo_count)}"
            else:
                content = words
            messages.append(ModelRequest(parts=[UserPromptPart(content)]))
            continue
        calls = [
            ToolCallPart(
                c.tool, c.arguments or {}, tool_call_id=f"{turn.id}:{c.position}"
            )
            for c in view.tool_calls
        ]
        if calls:
            messages.append(ModelResponse(parts=list(calls)))
            messages.append(
                ModelRequest(
                    parts=[
                        ToolReturnPart(
                            c.tool,
                            _replayed(c, turn.started_at, view.offer),
                            tool_call_id=f"{turn.id}:{c.position}",
                        )
                        for c in view.tool_calls
                    ]
                )
            )
        if turn.id in answering:
            continue
        if view.status == "done":
            # A reply that only asked has no words; its question is its tool call.
            if turn.text or not calls:
                messages.append(ModelResponse(parts=[TextPart(turn.text or "")]))
        else:
            messages.append(
                ModelResponse(
                    parts=[TextPart("(That reply failed before it finished.)")]
                )
            )
    return messages
