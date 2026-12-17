"""Suggestion runs: agent Turns the server starts on its own (T51, ADR 0010).

Implements TDD R2 7. Two kinds: the progression suggestion after a strength
session, to which T85 adds runs (services/training.qualifies), and the weekly
usual meal offer (services/usual_meal_runs.py), which queues its own runs and
has its own reasons to skip and its own Turn.

- **Due.** The write that makes a strength session qualify (Q8 default,
  awaiting Matt) inserts a `waiting` run in its own transaction, once per
  session (services/training.py), whoever recorded it.
- **Starting.** `kick` starts the User's waiting run: after a session write
  commits (the training and offer routers), after any reply ends
  (services/conversation.py) and at startup (`kick_all`). It claims the oldest
  waiting run and inserts its `running` suggestion Turn in one transaction, so
  R1's one-running-reply index keeps it from running beside the person's
  reply: then the run stays waiting, and that reply's end starts it. Two kicks
  at once claim it once (constitution 3.4).
- **Skipped**, with its reason and no Turn, when claimed: the session was
  deleted, no longer qualifies (`no_sets`: no working set with known reps,
  or for a run (T85) no timed paced rep or no rule that fits it), is on an
  off day (PLAN-9), the agent mode is Read only (AGT-20), or there is no
  model key.
- **Running** is an ordinary agent Turn of kind `suggestion` with no
  `reply_to`, under the whole-reply timeout, with the suggestion agent's tools:
  reads and `offer_changes` only. The write wrapper drafts any write in such a
  Turn (services/tools), so it can only offer (constitution 2.1).
- **Ending.** A Turn that opened an offer is shown with its card; one that
  offered nothing is hidden; a failed one shows as failed. A run whose process
  died reads failed once its Turn is stale, and nothing reruns it (1.9).

Log lines carry IDs and codes only (constitution 8.2).
"""

import asyncio
import itertools
import uuid
from collections.abc import Awaitable
from datetime import UTC, datetime
from typing import TYPE_CHECKING
from uuid import UUID

import structlog
from sqlalchemy import distinct, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from koach.models.suggestion_runs import SkippedReason, SuggestionRun
from koach.repositories.conversation import TurnRepository
from koach.repositories.entries import EntryRepository
from koach.repositories.off_days import OffDayRepository
from koach.repositories.suggestion_runs import SuggestionRunRepository
from koach.repositories.training import (
    RecordedSetRepository,
    TrainingSessionRepository,
)
from koach.services import conversation, conversations, offers, usual_meal_runs
from koach.services.agent_instructions import get_instructions
from koach.services.agent_mode import mode_for_write
from koach.services.profile import get_profile
from koach.services.training import qualifies
from koach.services.unit_of_work import Actor, unit_of_work

if TYPE_CHECKING:
    from pydantic_ai.models import Model

log = structlog.get_logger(__name__)

_kicks: set[asyncio.Task[None]] = set()
# A run was left waiting because the Box was at its cap: the next Turn to end
# anywhere kicks every User, not only its own (TDD R2 7).
_capped = False


def _spawn(work: Awaitable[object]) -> None:
    async def guarded() -> None:
        try:
            await work
        except Exception as error:
            # A run left waiting starts after the next reply or at startup.
            log.warning("suggestion_not_started", error=type(error).__name__)

    task = asyncio.create_task(guarded())
    _kicks.add(task)
    task.add_done_callback(_kicks.discard)


def kick(sessions: async_sessionmaker[AsyncSession], user_id: UUID) -> None:
    """Start the User's waiting run in the background, after the caller's commit."""
    _spawn(start_waiting(sessions, user_id))


def kick_all(sessions: async_sessionmaker[AsyncSession]) -> None:
    """In the background: start a waiting run of every User who has one.

    At startup, and after a Turn ends once the cap left a run waiting. A
    database that is not up yet stops nothing: the runs wait for the next
    reply's end instead.
    """
    _spawn(_start_all(sessions))


def after_turn(sessions: async_sessionmaker[AsyncSession], user_id: UUID) -> None:
    """A Turn ended: its User's run may start, and any the cap held back."""
    global _capped
    if _capped:
        _capped = False
        kick_all(sessions)
    else:
        kick(sessions, user_id)


def starting() -> bool:
    """Whether a kick is still claiming or starting a run on this process."""
    return bool(_kicks)


def idle() -> bool:
    """No run is being started and no agent Turn is running on this process."""
    return not starting() and not conversation.running()


async def _start_all(sessions: async_sessionmaker[AsyncSession]) -> None:
    async with sessions() as session:
        users = (
            await session.scalars(
                select(distinct(SuggestionRun.user_id)).where(
                    SuggestionRun.status == "waiting",
                    SuggestionRun.deleted_at.is_(None),
                )
            )
        ).all()
    for user_id in users:
        await start_waiting(sessions, user_id)


async def stop_kicks() -> None:
    """Shutdown: let no kick start a run past this point."""
    for task in list(_kicks):
        task.cancel()
    await asyncio.gather(*_kicks, return_exceptions=True)


async def _skip_reason(
    session: AsyncSession, user_id: UUID, run: SuggestionRun, has_key: bool
) -> SkippedReason | None:
    if run.kind == "usual_meal":
        return await usual_meal_runs.skip_reason(session, user_id, run, has_key)
    session_id = run.training_session_id
    assert session_id is not None
    entry = await EntryRepository(session, user_id).get(session_id)
    training = await TrainingSessionRepository(session, user_id).get(session_id)
    if entry is None or training is None:
        return "deleted"
    sets = (await RecordedSetRepository(session, user_id).for_sessions([session_id]))[
        session_id
    ]
    if not await qualifies(session, user_id, training, sets):
        # It stopped qualifying: no known working set, or a run's paces or
        # rule are gone (T85).
        return "no_sets"
    if await OffDayRepository(session, user_id).is_off(entry.local_date):
        return "off_day"
    if await mode_for_write(session, user_id) == "read_only":
        return "read_only"
    if not has_key:
        return "no_model_key"
    return None


async def start_waiting(
    sessions: async_sessionmaker[AsyncSession], user_id: UUID
) -> UUID | None:
    """Claim the User's oldest waiting run and start its Turn; returns the Turn.

    Skips, oldest first, every waiting run that may not run. Returns None when
    none is left or a reply is running; the run then stays waiting, and that
    reply's end starts it. At the Box's cap it stays waiting too, and the next
    Turn to end anywhere starts it.
    """
    global _capped
    model = await conversation.model_for(sessions, user_id)
    actor = conversation.agent_actor(user_id)
    run: SuggestionRun | None = None

    async def claim() -> UUID | None:
        nonlocal run
        started = await _claim(sessions, actor, model is not None)
        if started is None:
            return None
        turn_id, run = started
        return turn_id

    async def suggest(reply: "conversation._Reply") -> str:
        assert model is not None and run is not None
        if run.kind == "usual_meal":
            return await usual_meal_runs.suggest(reply, sessions, actor, model, run)
        assert run.training_session_id is not None
        return await _suggest(reply, sessions, actor, model, run.training_session_id)

    try:
        return await conversation.start_agent_turn(
            sessions, actor, claim, suggest, suggestion=True
        )
    except conversation.AgentBusyError:
        _capped = True
        return None


async def _claim(
    sessions: async_sessionmaker[AsyncSession], actor: Actor, has_key: bool
) -> tuple[UUID, SuggestionRun] | None:
    """Skip what may not run, then start the oldest waiting run as a Turn.

    Returns (the Turn, the run), or None when no run is waiting or a
    reply is running. One transaction: a second claim waits on the run's row
    lock, then finds it no longer waiting (constitution 3.4).
    """
    user_id = actor.user_id
    now = datetime.now(UTC)
    async with unit_of_work(actor, sessions) as session:
        turns = TurnRepository(session, user_id)
        runs = SuggestionRunRepository(session, user_id)
        # A Turn that died with its process ends its run as failed, never rerun.
        await turns.fail_stale(now - conversation.STALE_AFTER)
        await offers.drop_failed(session, user_id)
        await runs.fail_lost(now - conversation.STALE_AFTER)
        while (run := await runs.oldest_waiting()) is not None:
            reason = await _skip_reason(session, user_id, run, has_key)
            if reason is None:
                break
            await runs.skip(run.id, reason)
            log.info("suggestion_skipped", run_id=str(run.id), reason=reason)
        if run is None:
            return None
        turn_id = uuid.uuid4()
        # Its own conversation, titled with what it suggests once it offers
        # (ADR 0017).
        title = (
            usual_meal_runs.TITLE
            if run.kind == "usual_meal"
            else "A suggestion after your session"
        )
        into = await conversations.for_suggestion_run(session, user_id, run.id, title)
        if not await turns.start_suggestion(turn_id, conversation.AGENT_ID, into):
            # A reply is running: its end starts this run.
            return None
        await runs.start(run.id, turn_id)
        return turn_id, run


async def _suggest(
    reply: "conversation._Reply",
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    model: "Model",
    session_id: UUID,
) -> str:
    from pydantic_ai.usage import UsageLimits

    from koach.agents.suggestions import SuggestionDeps, suggester
    from koach.domain.dates import local_date
    from koach.services.training_digest import training_digest

    profile = await get_profile(sessions, actor.user_id)
    person_instructions = await get_instructions(sessions, actor.user_id)
    now = datetime.now(UTC)
    deps = SuggestionDeps(
        now=now,
        time_zone=profile.time_zone,
        instructions=person_instructions.text,
        training=await training_digest(
            sessions, actor.user_id, local_date(now, profile.time_zone)
        ),
    )
    tools = conversation.toolset(
        reply, sessions, actor, itertools.count(), offer_only=True
    )
    result = await suggester.run(
        # IDs only: the session's words reach the model through its tools.
        f"The person just recorded training session {session_id}. Decide whether "
        "a progression change is due, and offer it if so.",
        model=model,
        deps=deps,
        toolsets=[tools],
        usage_limits=UsageLimits(
            request_limit=conversation.MAX_MODEL_REQUESTS,
            tool_calls_limit=conversation.MAX_TOOL_CALLS,
        ),
    )
    return result.output
