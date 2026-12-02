"""Offers from external agents over MCP (T59, R3 TDD 6, ADR 0012).

An external agent has no reply that ends, so its offer is drafted whole in one
call and sits on an agent Turn of its own, `uuid5(offer_id, "turn")`, whose text
is the agent's message; the call that made it is position 0 there. The hourly
Turn keeps the agent's reads, direct writes and refusals (6.1). The catalog's
write wrapper sends here, after reading the mode `FOR SHARE` (6.2):

- `offer_changes`, in any mode but Read only: the offer's ID is the agent's
  `id`, and each create in it carries the `id` the agent chose (6.3).
- A plain write that drafts: in outside agents' Ask first, and a tool on
  `ALWAYS_OFFERS` (Instructions and skills) in Ask first and Apply directly
  alike (T80, ADR 0020). It is an offer of one write with no title or message
  (6.4). A create's offer is `uuid5(created_id, "offer")`.

**Repeats** (constitution 3.4). An offer's `input_digest` is the SHA-256 of
the call's canonical tool name and input, its `id` included. An offer with a
derived ID is found by that ID, open or closed, and other input under it is
`409 conflict`; any other one-write offer is found among the agent's open
offers by its digest. A repeat returns the offer as it stands and saves no
second tool call.

**Limits.** At most 20 open offers per external agent (Q2 default, awaiting
Matt); the built-in agent has none. Each MCP write first locks the agent's key
or connection row (`api_keys.hold_agent`), so two calls of one agent count,
and find each other, in turn, and a revoke, which closes the agent's open
offers in its own transaction (`api_keys.close_for_agent`), cannot interleave
with a draft.
"""

import hashlib
import json
import uuid
from dataclasses import dataclass
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from koach.errors import AppError
from koach.models.offers import Offer, OfferStatus
from koach.repositories.base import ConflictError
from koach.repositories.conversation import TurnRepository
from koach.services import conversations, offers
from koach.services.tools import (
    CatalogTool,
    ToolInput,
    ToolInputError,
    ToolOutcome,
    UntrustedText,
    pop_client_id,
)
from koach.services.tools.offers import (
    OFFER_CHANGES,
    OfferChangesIn,
    OfferedWriteReply,
)
from koach.services.unit_of_work import Actor

# The most offers one external agent leaves open at a time (6.5, Q2 default).
MAX_OPEN = 20


class TooManyOpenOffersError(AppError):
    status_code = 409
    code = "too_many_open_offers"

    def __init__(self) -> None:
        super().__init__(
            "Ask the person to apply or decline the open offers in Koach first."
        )


@dataclass(frozen=True)
class ExternalOffer:
    """Where the call is saved, and what it replies.

    `turn_id` is the offer's own Turn, and the call is its position 0. A
    `repeat` saves nothing: its call is already there.
    """

    turn_id: UUID
    outcome: ToolOutcome
    repeat: bool = False


# Every offer's reply says where it waits, so an agent in Apply directly
# whose Instructions or skill write became an offer says so (T80, ADR 0020).
WAITING = (
    "Nothing has changed yet: this offer is waiting in Koach, where only the"
    " person applies or declines it. Tell them it is there."
)


class OneWriteReply(BaseModel):
    """A plain write offered, not recorded: in Ask first, or on `ALWAYS_OFFERS`."""

    offered: Literal[True] = True
    offer_id: UUID
    status: OfferStatus
    line: UntrustedText
    created_id: UUID | None
    # Only while it is open: a repeat can return one already applied or declined.
    note: str | None


class WholeOfferReply(BaseModel):
    """`offer_changes` over MCP: the offer, which only the person applies (6.3)."""

    offer_id: UUID
    status: OfferStatus
    lines: list[OfferedWriteReply]
    # How many of each kind of change, by noun: the card's count.
    count: dict[str, int]
    note: str | None


def input_digest(name: str, client_id: UUID | None, arguments: dict[str, Any]) -> str:
    """The SHA-256 of a call's canonical tool name and input, its `id` included."""
    canonical = json.dumps(
        {"tool": name, "id": str(client_id) if client_id else None, "input": arguments},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    return hashlib.sha256(canonical.encode()).hexdigest()


async def _repeated(
    session: AsyncSession, actor: Actor, offer_id: UUID | None, digest: str
) -> Offer | None:
    """The offer this call already made, or None; other input under its ID is
    `ConflictError`."""
    if offer_id is not None:
        existing = await session.scalar(
            select(Offer).where(Offer.id == offer_id, Offer.user_id == actor.user_id)
        )
        if existing is None:
            return None
        if (
            existing.deleted_at is not None
            or existing.agent_id != actor.agent_id
            or existing.input_digest != digest
        ):
            raise ConflictError(f"{offer_id} already exists with different input")
        return existing
    return await session.scalar(
        select(Offer)
        .where(
            Offer.user_id == actor.user_id,
            Offer.agent_id == actor.agent_id,
            Offer.input_digest == digest,
            Offer.status == "open",
            Offer.deleted_at.is_(None),
        )
        .order_by(Offer.created_at)
        .limit(1)
    )


def _whole(
    catalog: dict[str, CatalogTool], offer_id: UUID, body: OfferChangesIn
) -> list["offers.Drafting"]:  # quoted: `offers` is still importing
    """`offer_changes`' writes, each checked as its own tool's MCP call would be."""
    writes = []
    for index, write in enumerate(body.writes):
        arguments = dict(write.arguments)
        # A tool that is not a create over MCP may still derive an ID, as
        # add_system does, so every write gets one.
        fixed_id = uuid.uuid5(offer_id, str(index))
        spec = catalog.get(write.tool)
        try:
            if spec is not None and spec.creates:
                # A create carries the agent's own ID, as its MCP call does.
                fixed_id = pop_client_id(arguments)
            tool, parsed = offers.parse_write(catalog, index, write.tool, arguments)
        except ToolInputError as error:
            raise offers.DraftRefusedError(error, index + 1) from None
        writes.append(offers.Drafting(tool, parsed, fixed_id))
    return writes


async def _outcome(
    session: AsyncSession, actor: Actor, tool: CatalogTool, offer_id: UUID
) -> ToolOutcome:
    """The reply for the offer as it stands, and the references its call keeps."""
    offer = await session.scalar(
        select(Offer)
        .where(Offer.id == offer_id, Offer.user_id == actor.user_id)
        .execution_options(populate_existing=True)
    )
    assert offer is not None
    [view] = await offers.views(session, actor.user_id, [offer])
    lines = [
        OfferedWriteReply(position=w.position, line=w.line, created_id=w.created_id)
        for w in view.writes
    ]
    note = WAITING if offer.status == "open" else None
    reply: BaseModel
    if tool.name == OFFER_CHANGES:
        reply = WholeOfferReply(
            offer_id=offer.id,
            status=offer.status,
            lines=lines,
            count=dict(view.counts()),
            note=note,
        )
    else:
        [only] = lines
        reply = OneWriteReply(
            offer_id=offer.id,
            status=offer.status,
            line=only.line,
            created_id=only.created_id,
            note=note,
        )
    return ToolOutcome(
        reply=reply,
        result={
            "offered": True,
            "offer_id": str(offer.id),
            "positions": [w.position for w in view.writes],
            "created_ids": [str(w.created_id) for w in view.writes if w.created_id],
        },
        offer_id=offer.id,
    )


async def offer(
    session: AsyncSession,
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    tool: CatalogTool,
    body: ToolInput,
    arguments: dict[str, Any],
    client_id: UUID | None,
    catalog: dict[str, CatalogTool],
) -> ExternalOffer:
    """Draft an external agent's offer whole, open, on a Turn of its own.

    Runs in the wrapper's transaction (`session`), after the mode was read;
    `sessions` joins it. A refusal raises, and nothing is stored but the
    failed tool call the wrapper then saves on the hourly Turn.
    """
    assert actor.interface == "mcp" and actor.agent_id is not None
    digest = input_digest(tool.name, client_id, arguments)
    whole = tool.name == OFFER_CHANGES
    if whole:
        # The MCP server requires it: offer_changes takes the agent's ID.
        assert client_id is not None
        offer_id: UUID | None = client_id
    else:
        offer_id = uuid.uuid5(client_id, "offer") if client_id else None
    found = await _repeated(session, actor, offer_id, digest)
    if found is not None:
        return ExternalOffer(
            found.turn_id, await _outcome(session, actor, tool, found.id), repeat=True
        )
    open_now = await session.scalar(
        select(func.count())
        .select_from(Offer)
        .where(
            Offer.user_id == actor.user_id,
            Offer.agent_id == actor.agent_id,
            Offer.status == "open",
            Offer.deleted_at.is_(None),
        )
    )
    if (open_now or 0) >= MAX_OPEN:
        raise TooManyOpenOffersError()
    offer_id = offer_id or uuid.uuid4()
    turn_id = uuid.uuid5(offer_id, "turn")
    title = message = None
    if whole:
        assert isinstance(body, OfferChangesIn)
        title, message = body.title, body.message
        writes = _whole(catalog, offer_id, body)
    else:
        writes = [offers.Drafting(tool, body, client_id or uuid.uuid5(turn_id, "0"))]
    await TurnRepository(session, actor.user_id).create(
        turn_id,
        conversation_id=await conversations.for_agent(session, actor),
        author="agent",
        agent_id=actor.agent_id,
        reply_to=None,
        text=message,
        status="done",
    )
    try:
        await offers.draft(
            sessions,
            actor,
            turn_id,
            writes,
            catalog,
            offers.Opening(offer_id, digest, title),
        )
    except offers.DraftRefusedError as error:
        if whole:
            raise
        # One write: its position says nothing, but the hint may (6.4).
        raise offers.DraftRefusedError(error.error, None, alone=True) from error
    return ExternalOffer(turn_id, await _outcome(session, actor, tool, offer_id))
