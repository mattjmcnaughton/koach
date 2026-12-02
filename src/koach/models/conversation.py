"""The conversation: Turns and the tool calls agents make in them (TDD 5.7, D7).

Both are User data, kept for the life of the account and removed only by
Delete all my data's cascade (PRIV-9). Neither holds an image or a copy of an
entry: a tool call's arguments and result are references only, and the
conversation re-reads what they point to.
"""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, SmallInteger, Text
from sqlalchemy import text as sql
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from koach.db import Base
from koach.models.base import UserOwned

Author = Literal["person", "agent"]
TurnStatus = Literal["running", "done", "failed"]
TurnKind = Literal["reply", "suggestion"]
ToolCallStatus = Literal["done", "failed"]
StartedBy = Literal["person", "external_agent", "suggestion_run"]


class Conversation(UserOwned, Base):
    """One conversation: the person's, an external agent's, or a suggestion run's.

    Its Turns are the agent's whole memory of it (ADR 0017). `last_turn_at` is
    kept by a trigger as each Turn is saved; `seen_at` is when the person last
    opened it. Archiving hides it from the list and deletes nothing.
    """

    __tablename__ = "conversations"

    title: Mapped[str] = mapped_column(Text)
    started_by: Mapped[StartedBy] = mapped_column(Text)
    agent_id: Mapped[str | None] = mapped_column(Text)
    suggestion_run_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("suggestion_runs.id", ondelete="CASCADE")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=sql("clock_timestamp()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=sql("clock_timestamp()")
    )
    last_turn_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Turn(UserOwned, Base):
    """The person's words, or one agent reply with the tool calls it made.

    A person's Turn has a client-chosen ID and is `done` once saved. An agent
    Turn is `running` only while its reply runs; its text is written once, when
    it ends.
    """

    __tablename__ = "turns"

    conversation_id: Mapped[UUID] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE")
    )
    author: Mapped[Author] = mapped_column(Text)
    agent_id: Mapped[str | None] = mapped_column(Text)
    reply_to: Mapped[UUID | None] = mapped_column(
        ForeignKey("turns.id", ondelete="CASCADE")
    )
    text: Mapped[str | None] = mapped_column(Text)
    # Written alongside `photo_count` until T84, for the release before T81.
    photo_sent: Mapped[bool] = mapped_column(Boolean, server_default="false")
    # Photos sent with the person's Turn (0-4); never the photos (AGT-6).
    photo_count: Mapped[int] = mapped_column(SmallInteger, server_default="0")
    status: Mapped[TurnStatus] = mapped_column(Text)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=sql("clock_timestamp()")
    )
    # A suggestion is an agent Turn the server starts on its own (TDD R2 7).
    kind: Mapped[TurnKind] = mapped_column(Text, server_default="reply")
    # A suggestion that offered nothing: saved, never shown (PRD 11).
    hidden: Mapped[bool] = mapped_column(Boolean, server_default="false")


class ToolCall(UserOwned, Base):
    """One tool call in an agent Turn, written with the operation it called."""

    __tablename__ = "tool_calls"

    turn_id: Mapped[UUID] = mapped_column(ForeignKey("turns.id", ondelete="CASCADE"))
    position: Mapped[int] = mapped_column(Integer)
    tool: Mapped[str] = mapped_column(Text)
    arguments: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    # A read's reply to the model, so later Turns replay what it returned;
    # capped (a longer one is a truncated string). Absent for writes.
    reply: Mapped[dict[str, Any] | str | None] = mapped_column(JSONB)
    entry_id: Mapped[UUID | None] = mapped_column()
    usual_meal_id: Mapped[UUID | None] = mapped_column()
    # The offer this call drafted into (TDD R2 6.1).
    offer_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("offers.id", ondelete="CASCADE")
    )
    status: Mapped[ToolCallStatus] = mapped_column(Text)
