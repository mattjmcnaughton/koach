"""Offers: drafting, applying, declining and reading them (TDD R2 6, ADR 0009).

An offer is an agent Turn's writes waiting for the person (constitution 2.1).
The catalog's write wrapper drafts into it (`draft`): in Ask first every write,
and in any mode but Read only, `offer_changes`. Nothing else calls `draft`.

**Drafting** a write, inside the wrapper's transaction with its tool call row:
the input was validated by the tool's own model; the ID it would create is
fixed (`created_id`), so later writes in the offer can name it and applying
creates it once; in a rolled-back savepoint the offer's earlier writes and
this one run through their tools as the agent with the offer on its actor, as
Apply runs them, so a domain refusal reaches the model as the tool's error and
nothing is drafted; the server writes the line
(`lines.py`), and a write touching a plan item with an outcome is refused
(PROP-4). In a suggestion Turn's offer, a write dated on an off day is refused
with `409 off_day` (TDD R2 7, PLAN-9). A recorded session's `fulfils: "auto"`
is resolved here, so its line names the plan item it will mark done and
applying marks that one.

**One offer per Turn**, at most `MAX_WRITES` writes, opened when the Turn ends
`done` and dropped when it fails (Q2 default, awaiting Matt), so a
half-drafted program can never be applied.

**Applying** is the person's alone (`PERSON_ONLY`, constitution 2.2): a
conditional `open → applied` update makes it happen once, and a second Apply
waits on the row lock, then returns the offer applied (3.4). Every write runs
through its catalog tool in that one transaction as the offering agent with
`offer_id` set, so sources and estimate marks stay the agent's (1.4, 1.5) and
the audit log ties the writes to the offer and to the person's update of it.
Any refusal rolls all of it back; the offer is then marked refused with the
position and code of the write that failed (1.9). Applying works in every
agent mode. **Not now** changes nothing but the offer.
"""

import uuid
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ValidationError
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from koach.domain.dates import local_date
from koach.errors import AppError, NotFoundError
from koach.models.conversation import Turn
from koach.models.offers import MAX_WRITES, Offer, OfferStatus, OfferWrite
from koach.models.plans import Outcome
from koach.models.profiles import Profile
from koach.repositories.base import ConflictError
from koach.repositories.conversation import turn_kind
from koach.repositories.off_days import OffDayRepository
from koach.services.api_keys import agent_names
from koach.services.offers.lines import LINES, NOUN_ORDER, LineContext
from koach.services.plans import OffDayError
from koach.services.profile import require_person_in_browser
from koach.services.tools import (
    CatalogTool,
    ToolCallContext,
    ToolInput,
    ToolInputError,
    ToolOutcome,
)
from koach.services.unit_of_work import Actor, unit_of_work

# Offers the person and agents see; drafting ones only at their running Turn.
DECIDED: tuple[OfferStatus, ...] = ("applied", "declined", "refused")
LISTED: tuple[OfferStatus, ...] = ("open", *DECIDED)


class OfferTooLargeError(AppError):
    status_code = 409
    code = "offer_too_large"

    def __init__(self) -> None:
        super().__init__(f"An offer holds at most {MAX_WRITES} changes.")


class OfferTouchesRecordedOutcomeError(AppError):
    status_code = 409
    code = "offer_touches_recorded_outcome"

    def __init__(self) -> None:
        super().__init__(
            "This changes a plan item that already has an outcome, so it can't "
            "be offered."
        )


class OfferClosedError(AppError):
    status_code = 409
    code = "offer_closed"

    def __init__(self) -> None:
        super().__init__("This offer is no longer open. Ask Koach for a fresh one.")


class AgentsOnlyError(AppError):
    """`POST /api/offers` for anyone but an agent: an offer is how an agent asks."""

    status_code = 403
    code = "agents_only"

    def __init__(self) -> None:
        super().__init__("Only an agent offers changes. Make the change directly.")


def require_agent(actor: Actor) -> None:
    """`POST /api/offers` is `AGENT_ONLY` (D25): the person changes things directly."""
    if actor.source != "agent":
        raise AgentsOnlyError()


def offer_id_for(turn_id: UUID) -> UUID:
    """The one offer of an agent Turn (PROP-3)."""
    return uuid.uuid5(turn_id, "offer")


# --- drafting -----------------------------------------------------------------


@dataclass(frozen=True)
class Drafted:
    offer_id: UUID
    position: int
    line: str
    created_id: UUID | None


@dataclass(frozen=True)
class _Creating(ToolCallContext):
    """A tool's context that notes whether the write asked for the ID it creates."""

    asked: list[bool] = field(default_factory=list)

    def derived_id(self) -> UUID:
        self.asked.append(True)
        return super().derived_id()


def stored_input(body: BaseModel) -> dict[str, Any]:
    """A write's input as stored: the fields given only, so an edit replays as one."""
    return body.model_dump(mode="json", exclude_unset=True)


async def _today(session: AsyncSession, user_id: UUID) -> LineContext:
    profile = await session.scalar(
        select(Profile).where(Profile.user_id == user_id, Profile.deleted_at.is_(None))
    )
    if profile is None:
        raise NotFoundError("This account has no profile yet. Sign in again.")
    today = local_date(datetime.now(UTC), profile.time_zone)
    return LineContext(session, user_id, today, profile.units)


async def _recorded(
    session: AsyncSession, user_id: UUID, plan_item_ids: Sequence[UUID]
) -> bool:
    """Whether any of these plan items has a live outcome (PROP-4)."""
    if not plan_item_ids:
        return False
    found = await session.scalar(
        select(func.count())
        .select_from(Outcome)
        .where(
            Outcome.user_id == user_id,
            Outcome.plan_item_id.in_(plan_item_ids),
            Outcome.deleted_at.is_(None),
        )
    )
    return bool(found)


def _resolved(name: str, body: ToolInput, outcome: ToolOutcome) -> ToolInput:
    """What a write left to drafting, as the dry run found it.

    A confirm's left out basis becomes what its preview listed on top of the
    offer's earlier writes (`outcome.resolved`, D39), so Apply checks that and
    refuses with `changed_since_listed` if it changed. A recorded session's
    `fulfils: "auto"` becomes the plan item it found or none, and a session
    recorded from its plan's `plan_item_id: "auto"`, or started live from it,
    the plan item it found, so Apply records the workout the line named (T73,
    T74).
    """
    if outcome.resolved:
        return body.model_copy(update=outcome.resolved)
    if getattr(body, "plan_item_id", None) == "auto":
        found = UUID(outcome.result["fulfilled"])
        return body.model_copy(update={"plan_item_id": found})
    if name != "record_training_session" or getattr(body, "fulfils", None) != "auto":
        return body
    found = outcome.result.get("fulfilled")
    return body.model_copy(update={"fulfils": UUID(found) if found else None})


@dataclass(frozen=True)
class Drafting:
    """One write to draft: its tool, validated input, and the ID it would create."""

    tool: CatalogTool
    body: ToolInput
    fixed_id: UUID


@dataclass(frozen=True)
class Opening:
    """An external agent's offer: created open, whole, in its call (R3 TDD 6.1)."""

    offer_id: UUID
    input_digest: str
    title: str | None


class DraftRefusedError(AppError):
    """A write its dry run refused: its code, and which write of the call it was.

    The message is fixed, since the refusal's own can quote what was sent.
    `alone` marks a write offered by itself, whose refusal may need another
    open offer (R3 TDD 6.4).
    """

    def __init__(
        self, error: AppError | ConflictError, position: int | None, alone: bool = False
    ) -> None:
        super().__init__("Koach refused a change in this offer.")
        if isinstance(error, AppError):
            self.status_code, self.code = error.status_code, error.code
        else:
            self.status_code, self.code = 409, "conflict"
        self.error, self.position, self.alone = error, position, alone

    def refs(self) -> dict[str, Any]:
        """What the tool call keeps beside the code (`tools._failure`)."""
        if self.alone:
            return {"offered_alone": True}
        return {} if self.position is None else {"position": self.position}


async def _turn_offer(
    session: AsyncSession, actor: Actor, turn_id: UUID
) -> tuple[Offer, list[OfferWrite]]:
    """The Turn's offer, locked and still drafting, created by its first write."""
    offer_id = offer_id_for(turn_id)
    offer = await session.scalar(
        select(Offer)
        .where(Offer.id == offer_id, Offer.user_id == actor.user_id)
        .with_for_update()
    )
    if offer is None:
        return await _new_offer(session, actor, turn_id, offer_id, None), []
    if offer.status != "drafting":
        raise OfferClosedError()
    return offer, list(await _writes(session, offer.id))


async def _new_offer(
    session: AsyncSession,
    actor: Actor,
    turn_id: UUID,
    offer_id: UUID,
    opening: Opening | None,
) -> Offer:
    """A Turn's first, drafting offer; with `opening`, an external agent's open one."""
    assert actor.agent_id is not None
    kind = await turn_kind(session, actor.user_id, turn_id)
    offer = Offer(
        id=offer_id,
        user_id=actor.user_id,
        turn_id=turn_id,
        agent_id=actor.agent_id,
        interface="mcp" if actor.interface == "mcp" else "agent",
        # A suggestion Turn's offer is a suggestion (TDD R2 7).
        kind="suggestion" if kind == "suggestion" else "requested",
        status="drafting",
    )
    if opening is not None:
        offer.status, offer.title = "open", opening.title
        offer.input_digest = opening.input_digest
    session.add(offer)
    await session.flush()
    return offer


async def _writes(session: AsyncSession, offer_id: UUID) -> Sequence[OfferWrite]:
    return (
        await session.scalars(
            select(OfferWrite)
            .where(OfferWrite.offer_id == offer_id, OfferWrite.deleted_at.is_(None))
            .order_by(OfferWrite.position)
        )
    ).all()


def _context(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    turn_id: UUID,
    write: OfferWrite,
) -> ToolCallContext:
    return ToolCallContext(
        sessions, actor, turn_id, write.position, client_id=write.created_id
    )


async def draft(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    turn_id: UUID,
    writes: Sequence[Drafting],
    catalog: dict[str, CatalogTool],
    opening: Opening | None = None,
) -> list[Drafted]:
    """Draft writes into an offer, in order, as one transaction or savepoint.

    `sessions` joins the wrapper's transaction. Into the Turn's offer, or with
    `opening`, into a new open offer of an external agent, whose caller has
    already checked for a repeat. One dry run covers the offer's earlier
    writes and these, each once (R3 TDD 6.3). A refusal raises
    `DraftRefusedError` naming the write, and the caller's transaction drops
    everything this drafted.
    """
    async with sessions() as session, session.begin():
        if opening is None:
            offer, earlier = await _turn_offer(session, actor, turn_id)
        else:
            offer = await _new_offer(session, actor, turn_id, opening.offer_id, opening)
            earlier = []
        if len(earlier) + len(writes) > MAX_WRITES:
            raise OfferTooLargeError()
        rows: list[OfferWrite] = []
        # The dry run writes as the offer would be applied, then rolls back:
        # with `offer_id` set, the Instructions and skill services run their
        # real checks too (TDD R2 6.6), and later writes see earlier ones.
        applying = replace(actor, offer_id=offer.id)
        dry_run = await session.begin_nested()
        # SAVEPOINT now, not lazily at this session's next statement: the tools
        # below write through other sessions on the same connection.
        await session.connection()
        try:
            for write in earlier:
                earlier_tool = catalog[write.tool]
                await earlier_tool.run(
                    _context(sessions, applying, turn_id, write),
                    earlier_tool.input.model_validate(write.input),
                )
            for index, drafting in enumerate(writes):
                try:
                    rows.append(
                        await _dry_run(
                            session,
                            sessions,
                            applying,
                            turn_id,
                            offer.id,
                            len(earlier) + index + 1,
                            drafting,
                            suggestion=offer.kind == "suggestion",
                        )
                    )
                except (AppError, ConflictError) as error:
                    raise DraftRefusedError(error, index + 1) from error
        finally:
            await dry_run.rollback()
        session.add_all(rows)
    return [Drafted(offer.id, r.position, r.line, r.created_id) for r in rows]


async def _dry_run(
    session: AsyncSession,
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    turn_id: UUID,
    offer_id: UUID,
    position: int,
    drafting: Drafting,
    *,
    suggestion: bool = False,
) -> OfferWrite:
    """Run one write inside the dry run, after those before it; return its row."""
    # Read again for each write: an earlier one may change the units or zone.
    lines = await _today(session, actor.user_id)
    body = drafting.body
    line_for = LINES[drafting.tool.name]
    line = await line_for(lines, body)
    if await _recorded(session, actor.user_id, line.plan_item_ids):
        raise OfferTouchesRecordedOutcomeError()
    context = _Creating(
        sessions, actor, turn_id, position, client_id=drafting.fixed_id, drafting=True
    )
    outcome = await drafting.tool.run(context, body)
    resolved = _resolved(drafting.tool.name, body, outcome)
    if resolved is not body:
        body = resolved
        line = await line_for(lines, body)
    if suggestion and await OffDayRepository(session, actor.user_id).any_on(line.dates):
        # PLAN-9: nothing suggested lands on an off day.
        raise OffDayError()
    return OfferWrite(
        id=uuid.uuid5(offer_id, str(position)),
        user_id=actor.user_id,
        offer_id=offer_id,
        position=position,
        tool=drafting.tool.name,
        input=stored_input(body),
        created_id=drafting.fixed_id if context.asked else None,
        line=line.text,
        noun=line.noun,
        count=line.count,
        plan_item_ids=list(line.plan_item_ids),
        dates=list(line.dates),
    )


def parse_write(
    catalog: dict[str, CatalogTool], index: int, name: str, arguments: dict[str, Any]
) -> tuple[CatalogTool, ToolInput]:
    """One of `offer_changes`' writes, checked as its own tool's call would be."""
    tool = catalog.get(name)
    if tool is None or not tool.writes or name not in LINES:
        raise ToolInputError(f"writes[{index}]: {name} is not a write tool.")
    try:
        return tool, tool.input.model_validate(arguments)
    except ValidationError as error:
        raise ToolInputError.of(error, f"writes.{index}.arguments.") from None


async def set_title(
    sessions: async_sessionmaker[AsyncSession], turn_id: UUID, title: str
) -> None:
    """The last title an `offer_changes` call gave (TDD R2 6.2)."""
    async with sessions() as session, session.begin():
        await session.execute(
            update(Offer)
            .where(Offer.id == offer_id_for(turn_id), Offer.status == "drafting")
            .values(title=title)
        )


async def settle(session: AsyncSession, turn_id: UUID, done: bool) -> UUID | None:
    """When the Turn ends: open its offer if it ended `done`, else drop it (Q2).

    Runs in the Turn's own finishing transaction. Returns the opened offer.
    """
    opened = await session.scalar(
        update(Offer)
        .where(Offer.id == offer_id_for(turn_id), Offer.status == "drafting")
        .values(status="open" if done else "dropped")
        .returning(Offer.id)
    )
    return opened if done else None


async def drop_failed(session: AsyncSession, user_id: UUID) -> None:
    """Drop the offers of Turns that died with their process (TDD 5.7)."""
    await session.execute(
        update(Offer)
        .where(
            Offer.user_id == user_id,
            Offer.status == "drafting",
            Offer.turn_id.in_(
                select(Turn.id).where(Turn.user_id == user_id, Turn.status == "failed")
            ),
        )
        .values(status="dropped")
    )


# --- reading ------------------------------------------------------------------


@dataclass(frozen=True)
class OfferView:
    offer: Offer
    writes: Sequence[OfferWrite]
    # Koach, or the key or connection's name, revoked or not (R3 TDD 6.6).
    agent_name: str
    # Where its Turn is, so a link opens that conversation at it (T81).
    conversation_id: UUID | None = None

    def counts(self) -> list[tuple[str, int]]:
        """How many of each noun, in `lines.NOUN_ORDER`, then as first drafted.

        A write counts its line's `count`: a program start, its workouts. A
        goal with a new first system counts one of each; making
        current a season the same offer creates is not another season.
        """
        found: Counter[str] = Counter()
        created: set[UUID] = set()
        for write in self.writes:
            if write.tool == "make_season_current" and (
                UUID(write.input["season_id"]) in created
            ):
                continue
            found[write.noun] += write.count
            if write.tool == "add_goal" and write.input.get("first_system"):
                found["system"] += 1
            if write.created_id is not None:
                created.add(write.created_id)
        rank = {noun: i for i, noun in enumerate(NOUN_ORDER)}
        return sorted(found.items(), key=lambda pair: rank.get(pair[0], len(rank)))

    def refused_line(self) -> str | None:
        for write in self.writes:
            if write.position == self.offer.refused_position:
                return write.line
        return None


async def views(
    session: AsyncSession, user_id: UUID, offers: Sequence[Offer]
) -> list[OfferView]:
    if not offers:
        return []
    rows = (
        await session.scalars(
            select(OfferWrite)
            .where(
                OfferWrite.user_id == user_id,
                OfferWrite.offer_id.in_([o.id for o in offers]),
                OfferWrite.deleted_at.is_(None),
            )
            .order_by(OfferWrite.position)
        )
    ).all()
    by_offer: dict[UUID, list[OfferWrite]] = {}
    for row in rows:
        by_offer.setdefault(row.offer_id, []).append(row)
    names = await agent_names(session, user_id, {o.agent_id for o in offers})
    where = dict(
        (
            await session.execute(
                select(Turn.id, Turn.conversation_id).where(
                    Turn.user_id == user_id, Turn.id.in_([o.turn_id for o in offers])
                )
            )
        )
        .tuples()
        .all()
    )
    return [
        OfferView(
            o,
            by_offer.get(o.id, []),
            agent_name=names[o.agent_id],
            conversation_id=where.get(o.turn_id),
        )
        for o in offers
    ]


async def for_turns(
    session: AsyncSession, user_id: UUID, turn_ids: Sequence[UUID]
) -> dict[UUID, OfferView]:
    """Each Turn's offer, dropped ones too: callers show only what is shown."""
    if not turn_ids:
        return {}
    found = (
        await session.scalars(
            select(Offer).where(
                Offer.user_id == user_id,
                Offer.turn_id.in_(turn_ids),
                Offer.deleted_at.is_(None),
            )
        )
    ).all()
    return {v.offer.turn_id: v for v in await views(session, user_id, found)}


async def list_offers(
    sessions: async_sessionmaker[AsyncSession],
    user_id: UUID,
    status: Literal["open", "applied", "declined", "refused"] | None = None,
    limit: int = 20,
) -> list[OfferView]:
    """Offers newest first; never a dropped or still drafting one (6.5)."""
    async with sessions() as session:
        found = (
            await session.scalars(
                select(Offer)
                .where(
                    Offer.user_id == user_id,
                    Offer.deleted_at.is_(None),
                    Offer.status.in_([status] if status else LISTED),
                )
                .order_by(Offer.created_at.desc(), Offer.id)
                .limit(limit)
            )
        ).all()
        return await views(session, user_id, found)


async def _get(session: AsyncSession, user_id: UUID, offer_id: UUID) -> Offer:
    offer = await session.scalar(
        select(Offer).where(
            Offer.id == offer_id,
            Offer.user_id == user_id,
            Offer.deleted_at.is_(None),
            Offer.status != "dropped",
        )
    )
    if offer is None:
        raise NotFoundError()
    return offer


async def get_offer(
    sessions: async_sessionmaker[AsyncSession], user_id: UUID, offer_id: UUID
) -> OfferView:
    async with sessions() as session:
        offer = await _get(session, user_id, offer_id)
        return (await views(session, user_id, [offer]))[0]


# --- applying and declining ---------------------------------------------------


@dataclass(frozen=True)
class Applied:
    view: OfferView
    # PLAN-11's "Planned rest: mark as replaced?" after an applied session.
    replace_rest_offer: UUID | None = None


class _RefusedError(Exception):
    def __init__(self, position: int, code: str) -> None:
        self.position = position
        self.code = code


async def _claim(
    session: AsyncSession, user_id: UUID, offer_id: UUID, status: OfferStatus
) -> bool:
    """`open → status`, once: a second caller waits on the row, then finds none."""
    claimed = await session.scalar(
        update(Offer)
        .where(
            Offer.id == offer_id,
            Offer.user_id == user_id,
            Offer.status == "open",
            Offer.deleted_at.is_(None),
        )
        .values(status=status, decided_at=func.now())
        .returning(Offer.id)
    )
    return claimed is not None


async def apply_offer(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    offer_id: UUID,
    catalog: dict[str, CatalogTool],
) -> Applied:
    """Apply an open offer whole, as the person (6.4); a repeat returns it."""
    require_person_in_browser(actor)
    replace_rest: UUID | None = None
    try:
        async with unit_of_work(actor, sessions) as session:
            if not await _claim(session, actor.user_id, offer_id, "applied"):
                offer = await _get(session, actor.user_id, offer_id)
                if offer.status != "applied":
                    raise OfferClosedError()
                return Applied((await views(session, actor.user_id, [offer]))[0])
            offer = await _get(session, actor.user_id, offer_id)
            writes = await _writes(session, offer.id)
            for write in writes:
                if await _recorded(session, actor.user_id, write.plan_item_ids):
                    raise _RefusedError(
                        write.position, OfferTouchesRecordedOutcomeError.code
                    )
            joined = async_sessionmaker(
                bind=await session.connection(),
                join_transaction_mode="create_savepoint",
                expire_on_commit=False,
            )
            agent = Actor(
                user_id=actor.user_id,
                source="agent",
                interface=offer.interface,
                agent_id=offer.agent_id,
                request_id=actor.request_id,
                offer_id=offer.id,
            )
            for write in writes:
                tool = catalog[write.tool]
                try:
                    outcome = await tool.run(
                        _context(joined, agent, offer.turn_id, write),
                        tool.input.model_validate(write.input),
                    )
                except (AppError, ConflictError, ValidationError) as error:
                    # Any refusal is the line's, so the person sees which one.
                    code = (
                        error.code
                        if isinstance(error, AppError)
                        else "conflict"
                        if isinstance(error, ConflictError)
                        else "validation_failed"
                    )
                    raise _RefusedError(write.position, code) from error
                rest = outcome.result.get("replace_rest_offer")
                if rest:
                    replace_rest = UUID(rest)
    except _RefusedError as refused:
        # Nothing was applied, so no prompt a rolled-back write made is shown.
        replace_rest = None
        async with unit_of_work(actor, sessions) as session:
            await session.execute(
                update(Offer)
                .where(
                    Offer.id == offer_id,
                    Offer.user_id == actor.user_id,
                    Offer.status == "open",
                )
                .values(
                    status="refused",
                    refused_position=refused.position,
                    refused_code=refused.code,
                    decided_at=func.now(),
                )
            )
    return Applied(await get_offer(sessions, actor.user_id, offer_id), replace_rest)


async def decline_offer(
    sessions: async_sessionmaker[AsyncSession], actor: Actor, offer_id: UUID
) -> OfferView:
    """Not now: only the offer changes (constitution 2.1); a repeat returns it."""
    require_person_in_browser(actor)
    async with unit_of_work(actor, sessions) as session:
        if not await _claim(session, actor.user_id, offer_id, "declined"):
            offer = await _get(session, actor.user_id, offer_id)
            if offer.status != "declined":
                raise OfferClosedError()
    return await get_offer(sessions, actor.user_id, offer_id)
