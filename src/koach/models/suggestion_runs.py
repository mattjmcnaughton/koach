"""Suggestion runs: agent Turns the server starts on its own (T51, TDD R2 7).

A run is a row, claimed once (ADR 0010). Two kinds: the progression
suggestion after a strength session, and the weekly usual meal offer, one run
per meal the person keeps eating (the daily review is archived). User data,
kept with the conversation for the life of the account (PRIV-9).
"""

from datetime import datetime
from typing import Literal
from uuid import UUID

from sqlalchemy import ARRAY, DateTime, ForeignKey, Text
from sqlalchemy import text as sql
from sqlalchemy.orm import Mapped, mapped_column

from koach.db import Base
from koach.models.base import UserOwned

SuggestionKind = Literal["progression", "usual_meal"]
RunStatus = Literal["waiting", "running", "done", "failed", "skipped"]
SkippedReason = Literal[
    "off_day", "read_only", "no_sets", "deleted", "no_model_key", "covered"
]


class SuggestionRun(UserOwned, Base):
    """Waiting until claimed, then running as its Turn, then how it ended."""

    __tablename__ = "suggestion_runs"

    kind: Mapped[SuggestionKind] = mapped_column(Text)
    # The session a progression run follows.
    training_session_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("entries.id", ondelete="CASCADE")
    )
    # A usual meal run's foods, normalized and sorted (domain/usual_meals.py),
    # and the recorded meal whose portions its offer copies.
    foods: Mapped[list[str] | None] = mapped_column(ARRAY(Text))
    meal_id: Mapped[UUID | None] = mapped_column()
    turn_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("turns.id", ondelete="CASCADE")
    )
    status: Mapped[RunStatus] = mapped_column(Text)
    skipped_reason: Mapped[SkippedReason | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=sql("clock_timestamp()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=sql("clock_timestamp()")
    )
