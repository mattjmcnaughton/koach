"""Offer tools: offer changes, and read the offers already made (T40, T59).

`offer_changes` (AGT-13) is how an agent offers what it starts on its own:
`{title, message, writes: [{tool, arguments}]}`, each a catalog write tool. Its
writes are checked with one dry run over the whole list, in order (R3 TDD 6.3);
if any is refused, the call is refused with that write's position and code, and
nothing from it is drafted, since it all runs in the call's one transaction.
The operation behind it, `POST /api/offers`, is the one `AGENT_ONLY` operation
(D25). Read only refuses it. The model gives the title and message only: each
line is the server's (`services/offers/lines.py`).

The built-in agent's call drafts into its Turn's one offer, which opens when the
Turn ends. Over MCP the call is the whole offer, on a Turn of its own, with an
`id` the agent chose and creates carrying theirs (`services/offers/external.py`,
ADR 0012); this module's `run` is the built-in agent's.

`read_offers` and `read_offer` let an agent see what is already open, so it
does not offer it again. Applying and declining are the person's alone and
have no tool (`PERSON_ONLY`). Lines and titles reach the model as
`UntrustedText`: names in them are the person's words.
"""

import uuid
from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from koach.models.offers import MAX_WRITES, OfferStatus
from koach.services import offers
from koach.services.tools import (
    CatalogTool,
    ToolCallContext,
    ToolInput,
    ToolOutcome,
    UntrustedText,
)

OFFER_CHANGES = "offer_changes"


# --- reads --------------------------------------------------------------------


class OfferLineReply(BaseModel):
    position: int
    line: UntrustedText


class OfferReply(BaseModel):
    id: UUID
    turn_id: UUID
    agent_id: str
    title: UntrustedText | None
    status: OfferStatus
    lines: list[OfferLineReply]
    counts: dict[str, int]
    refused_position: int | None
    refused_code: str | None
    decided_at: datetime | None
    created_at: datetime


def offer_reply(view: "offers.OfferView") -> OfferReply:
    offer = view.offer
    return OfferReply(
        id=offer.id,
        turn_id=offer.turn_id,
        agent_id=offer.agent_id,
        title=offer.title,
        status=offer.status,
        lines=[OfferLineReply(position=w.position, line=w.line) for w in view.writes],
        counts=dict(view.counts()),
        refused_position=offer.refused_position,
        refused_code=offer.refused_code,
        decided_at=offer.decided_at,
        created_at=offer.created_at,
    )


class ReadOffersIn(ToolInput):
    """Offers newest first; `status: open` for those waiting for the person."""

    status: Literal["open", "applied", "declined", "refused"] | None = None
    limit: int = Field(default=20, ge=1, le=50)


class OffersReply(BaseModel):
    offers: list[OfferReply]


async def _read_offers(context: ToolCallContext, body: ReadOffersIn) -> ToolOutcome:
    found = await offers.list_offers(
        context.sessions, context.actor.user_id, body.status, body.limit
    )
    return ToolOutcome(
        reply=OffersReply(offers=[offer_reply(v) for v in found]),
        result={"read": "offers", "status": body.status},
    )


class ReadOfferIn(ToolInput):
    offer_id: UUID


async def _read_offer(context: ToolCallContext, body: ReadOfferIn) -> ToolOutcome:
    found = await offers.get_offer(
        context.sessions, context.actor.user_id, body.offer_id
    )
    return ToolOutcome(
        reply=offer_reply(found),
        result={"read": "offer", "offer_id": str(body.offer_id)},
    )


# --- offering -----------------------------------------------------------------


class OfferedWrite(ToolInput):
    """One write to offer: a catalog write tool and the arguments it takes."""

    tool: str = Field(min_length=1, max_length=80)
    arguments: dict[str, Any] = Field(default_factory=dict)


class OfferChangesIn(ToolInput):
    """What to offer. There is no line: Koach writes each change's line itself."""

    title: str | None = Field(default=None, min_length=1, max_length=80)
    # An external agent's explanation, shown above the card as plain text (R3
    # Q3). Koach's own agent explains in its reply instead, so it is not stored.
    message: str | None = Field(default=None, min_length=1, max_length=2000)
    writes: list[OfferedWrite] = Field(min_length=1, max_length=MAX_WRITES)


class OfferedWriteReply(BaseModel):
    position: int
    line: UntrustedText
    created_id: UUID | None


class OfferChangesReply(BaseModel):
    offered: Literal[True] = True
    offer_id: UUID
    writes: list[OfferedWriteReply]


async def _offer_changes(context: ToolCallContext, body: OfferChangesIn) -> ToolOutcome:
    # The catalog is built from this module, so it is read when the tool runs.
    from koach.services.tools import CATALOG

    actor = context.actor
    offers.require_agent(actor)
    parsed = [
        offers.parse_write(CATALOG, index, write.tool, write.arguments)
        for index, write in enumerate(body.writes)
    ]
    drafted = await offers.draft(
        context.sessions,
        actor,
        context.turn_id,
        [
            # Each write's own ID, fixed by this call's place in the Turn.
            offers.Drafting(
                tool, write, uuid.uuid5(context.turn_id, f"{context.position}/{index}")
            )
            for index, (tool, write) in enumerate(parsed)
        ],
        CATALOG,
    )
    offer_id = drafted[0].offer_id
    if body.title is not None:
        await offers.set_title(context.sessions, context.turn_id, body.title)
    return ToolOutcome(
        reply=OfferChangesReply(
            offer_id=offer_id,
            writes=[
                OfferedWriteReply(
                    position=d.position, line=d.line, created_id=d.created_id
                )
                for d in drafted
            ],
        ),
        result={
            "offered": True,
            "offer_id": str(offer_id),
            "positions": [d.position for d in drafted],
            "created_ids": [str(d.created_id) for d in drafted if d.created_id],
        },
        offer_id=offer_id,
    )


OFFER_TOOLS: tuple[CatalogTool, ...] = (
    CatalogTool(
        name="read_offers",
        description=(
            "The offers you and other agents made, newest first, with each "
            "line and its status: open (waiting for the person), applied, "
            "declined (not now) or refused. Read the open ones before offering, "
            "so you never offer the same change twice."
        ),
        operation="GET /api/offers",
        input=ReadOffersIn,
        run=_read_offers,
        writes=False,
    ),
    CatalogTool(
        name="read_offer",
        description="One offer, with its lines and status.",
        operation="GET /api/offers/{offer_id}",
        input=ReadOfferIn,
        run=_read_offer,
        writes=False,
    ),
    CatalogTool(
        name=OFFER_CHANGES,
        description=(
            "Offer changes for the person to apply in Koach with one tap: a "
            "short title, a short message saying why (agents outside Koach "
            "only), and the writes, each a write tool's name and the arguments "
            "you would call it with, in order. Nothing changes until the "
            "person applies the offer; they apply all of it or none, and no "
            "tool can apply it for them: read_offer shows whether they did. "
            "Koach's own agent: every change you offer in this reply joins "
            "one offer, so a later call may name an ID an earlier write "
            "creates (created_id in its reply). Agents outside Koach: the "
            "call is the whole offer, with an id you choose; each create in "
            "it takes an id you choose in its arguments, and later writes "
            "refer to it. If any write is refused, nothing from the call is "
            "offered, and the error names its position: fix it and call "
            "again. Never say it is applied."
        ),
        operation="POST /api/offers",
        input=OfferChangesIn,
        run=_offer_changes,
        writes=True,
        # Over MCP the offer takes an ID the agent chooses (R3 TDD 6.3).
        creates=True,
    ),
)
