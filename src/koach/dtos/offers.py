"""Offers as the API returns them (TDD R2 6.5, ADR 0009).

Every line is the server's own (`services/offers/lines.py`); the title is the
model's, plain text, which the card shows as text (constitution 4.3).
"""

from datetime import datetime
from typing import TYPE_CHECKING, Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from koach.models.offers import MAX_WRITES, OfferStatus

if TYPE_CHECKING:
    from koach.services.offers import Applied, OfferView

ListedStatus = Literal["open", "applied", "declined", "refused"]


class DraftedTextOut(BaseModel):
    """The Markdown an Instructions or skill write would save (TDD R2 6.6).

    The agent's own words: the card renders them through `SafeText`, behind
    "Show all" past 8 lines, with a skill's name and when to use it.
    """

    markdown: str | None
    name: str | None
    when_to_use: str | None


class OfferLineOut(BaseModel):
    position: int
    line: str
    noun: str
    # The write tool, so the card's button can name the change: "Add rest day".
    tool: str
    # Set only for edit_instructions, create_skill and edit_skill.
    drafted: DraftedTextOut | None = None


_DRAFTS_TEXT = {"edit_instructions", "create_skill", "edit_skill"}


def _drafted(tool: str, given: dict[str, Any]) -> DraftedTextOut | None:
    if tool not in _DRAFTS_TEXT:
        return None
    drafted = DraftedTextOut(
        # Instructions are `text`; a skill's are `instructions`.
        markdown=given.get("text", given.get("instructions")),
        name=given.get("name"),
        when_to_use=given.get("when_to_use"),
    )
    return drafted if drafted.model_dump(exclude_none=True) else None


class OfferCountOut(BaseModel):
    """How many changes of one kind, as the card's count reads: "6 workouts"."""

    noun: str
    count: int


class OfferOut(BaseModel):
    id: UUID
    turn_id: UUID
    # The conversation its Turn is in, so a link opens there at it (T81).
    conversation_id: UUID | None = None
    agent_id: str
    # Koach, or the external agent's key or connection name (R3 TDD 6.6).
    agent_name: str
    title: str | None
    # `drafting` only at a Turn still running; never `dropped`.
    status: OfferStatus
    lines: list[OfferLineOut]
    counts: list[OfferCountOut]
    # Which line failed when applied, from 1, its error code, and that line.
    refused_position: int | None
    refused_code: str | None
    refused_line: str | None
    # Declined because its agent was disconnected, not by the person (R3 Q10).
    disconnected: bool
    decided_at: datetime | None
    created_at: datetime

    @classmethod
    def of(cls, view: "OfferView") -> "OfferOut":
        offer = view.offer
        return cls(
            id=offer.id,
            turn_id=offer.turn_id,
            conversation_id=view.conversation_id,
            agent_id=offer.agent_id,
            agent_name=view.agent_name,
            title=offer.title,
            status=offer.status,
            lines=[
                OfferLineOut(
                    position=w.position,
                    line=w.line,
                    noun=w.noun,
                    tool=w.tool,
                    drafted=_drafted(w.tool, w.input),
                )
                for w in view.writes
            ],
            counts=[OfferCountOut(noun=n, count=c) for n, c in view.counts()],
            refused_position=offer.refused_position,
            refused_code=offer.refused_code,
            refused_line=view.refused_line(),
            disconnected=offer.disconnected,
            decided_at=offer.decided_at,
            created_at=offer.created_at,
        )


class OffersOut(BaseModel):
    offers: list[OfferOut]


class AppliedOut(BaseModel):
    """The offer as it stands, and any one-tap prompt its writes would show."""

    offer: OfferOut
    # PLAN-11: unrecorded planned rest that day, which the person may mark
    # replaced after an applied session.
    replace_rest_offer: UUID | None = None

    @classmethod
    def of(cls, applied: "Applied") -> "AppliedOut":
        return cls(
            offer=OfferOut.of(applied.view),
            replace_rest_offer=applied.replace_rest_offer,
        )


class OfferedWriteIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tool: str = Field(min_length=1, max_length=80)
    arguments: dict[str, Any] = Field(default_factory=dict)


class OfferIn(BaseModel):
    """An agent's offer: `offer_changes`. There is no line field (D23)."""

    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=80)
    writes: list[OfferedWriteIn] = Field(min_length=1, max_length=MAX_WRITES)
