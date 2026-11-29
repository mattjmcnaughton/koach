"""Offers: an agent's writes waiting for the person (TDD R2 6.1, ADR 0009).

One offer per agent Turn, with its writes in the order drafted. A write is a
catalog tool's name and its validated input, with the ID it creates fixed, and
the line the server wrote for it. Nothing an offer drafts is stored anywhere
else until the person applies it (constitution 2.1). User data, kept with the
conversation for the life of the account (PRIV-9).
"""

from datetime import date, datetime
from typing import Any, Literal
from uuid import UUID

from sqlalchemy import Date, DateTime, ForeignKey, Integer, Text, Uuid
from sqlalchemy import text as sql
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from koach.db import Base
from koach.models.base import UserOwned

# The most writes one offer holds (TDD R2 6.2): the dry run repeats them all.
MAX_WRITES = 50

OfferStatus = Literal["drafting", "open", "applied", "declined", "refused", "dropped"]
OfferKind = Literal["requested", "suggestion"]
OfferInterface = Literal["agent", "mcp"]


class Offer(UserOwned, Base):
    """Drafting while its Turn runs; open when it ends `done`, dropped if it fails."""

    __tablename__ = "offers"

    turn_id: Mapped[UUID] = mapped_column(ForeignKey("turns.id", ondelete="CASCADE"))
    agent_id: Mapped[str] = mapped_column(Text)
    interface: Mapped[OfferInterface] = mapped_column(Text)
    kind: Mapped[OfferKind] = mapped_column(Text)
    # The model's, plain text, at most 80 characters.
    title: Mapped[str | None] = mapped_column(Text)
    status: Mapped[OfferStatus] = mapped_column(Text)
    # Which write failed when applied, from 1, and why.
    refused_position: Mapped[int | None] = mapped_column(Integer)
    refused_code: Mapped[str | None] = mapped_column(Text)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=sql("clock_timestamp()")
    )
    # An external agent's call, hashed: a retry returns this offer (R3 TDD 6.4).
    input_digest: Mapped[str | None] = mapped_column(Text)
    # Declined because its agent was revoked, not by the person (R3 Q10).
    disconnected: Mapped[bool] = mapped_column(
        default=False, server_default=sql("false")
    )


class OfferWrite(UserOwned, Base):
    """One drafted write: what applying runs, and the line the card shows."""

    __tablename__ = "offer_writes"

    offer_id: Mapped[UUID] = mapped_column(ForeignKey("offers.id", ondelete="CASCADE"))
    position: Mapped[int] = mapped_column(Integer)
    tool: Mapped[str] = mapped_column(Text)
    input: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_id: Mapped[UUID | None] = mapped_column()
    line: Mapped[str] = mapped_column(Text)
    noun: Mapped[str] = mapped_column(Text)
    # How many of `noun` it makes: a program start's workouts (T48), else 1.
    count: Mapped[int] = mapped_column(Integer, server_default="1")
    plan_item_ids: Mapped[list[UUID]] = mapped_column(
        ARRAY(Uuid()),
        server_default="{}",
    )
    dates: Mapped[list[date]] = mapped_column(ARRAY(Date), server_default="{}")
