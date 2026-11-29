"""Goal values: the numbers a person records for a goal (T18, TDD 5.2, SEA-2e).

A goal value is a dated number in the goal's own unit, such as a 5 km time in
minutes, and is never converted (constitution 6.2). A date holds one live
value per goal, a partial unique index; recording on a date that has one
replaces it. Goal values are never estimates, so they carry no estimate marks.
Its goal repeats its User through a composite foreign key, so a value and its
goal have one owner. Migration 0014 creates the table.
"""

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import Date, DateTime, Numeric, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from koach.db import Base
from koach.models.base import UserOwned
from koach.models.seasons import Source


class GoalValue(UserOwned, Base):
    __tablename__ = "goal_values"

    goal_id: Mapped[UUID]
    on_date: Mapped[date] = mapped_column(Date)
    value: Mapped[Decimal] = mapped_column(Numeric)
    # Who recorded it; an edit keeps it (constitution 1.4, ADR 0008).
    source: Mapped[Source] = mapped_column(Text)
    agent_id: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
