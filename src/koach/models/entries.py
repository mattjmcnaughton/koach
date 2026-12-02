"""Entries and measurements, as class tables (ADR 0006, TDD 5.3).

`entries` holds what every entry kind has: its kind, local date and optional
local time (constitution 6.1), and its source, which the service takes from the
credential (1.4). Each kind's own values live in its child table, keyed by the
entry's ID: `measurements` here, meals, training sessions and reflections in
their tickets.

A measurement is one dated number with a unit. Steps and sleep are a day's
total, so a date has at most one live one of each (LOG-5); body weight can be
recorded several times a day. The measurement repeats its entry's User and date,
through a foreign key that follows the entry, so the entry and its values have
one owner and that rule is a partial unique index.
"""

from datetime import date, datetime, time
from decimal import Decimal
from typing import Literal
from uuid import UUID

from sqlalchemy import (
    ARRAY,
    Boolean,
    Date,
    DateTime,
    ForeignKeyConstraint,
    Numeric,
    Text,
    Time,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from koach.db import Base
from koach.domain.measurements import MeasurementKind
from koach.models.base import UserOwned

EntryKind = Literal["training_session", "meal", "drink", "measurement", "reflection"]
Source = Literal["person", "agent", "device"]
# Whether an entry's goals are settled (T72): `none` is the person's explicit
# No goal, never the same as `undecided` (constitution 1.1).
GoalLinks = Literal["undecided", "linked", "none"]
# Where an entry's goal link came from (T72).
LinkSource = Literal["plan", "inferred", "person", "agent"]

# Day totals: a date has at most one of each (LOG-5).
DAY_TOTALS: frozenset[MeasurementKind] = frozenset({"steps", "sleep"})
# The columns of `measurements` that can be estimates (D10).
MEASUREMENT_ESTIMABLE: tuple[str, ...] = ("value",)


class Entry(UserOwned, Base):
    __tablename__ = "entries"

    kind: Mapped[EntryKind] = mapped_column(Text)
    local_date: Mapped[date] = mapped_column(Date)
    local_time: Mapped[time | None] = mapped_column(Time)
    source: Mapped[Source] = mapped_column(Text)
    agent_id: Mapped[str | None] = mapped_column(Text)
    goal_links: Mapped[GoalLinks] = mapped_column(Text, server_default="undecided")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class EntryGoal(UserOwned, Base):
    """An entry served a goal (T72); at most one live focus per entry.

    Never updated: changing an entry's goals soft-deletes links and adds new
    ones, so each row keeps who or what linked it.
    """

    __tablename__ = "entry_goals"

    entry_id: Mapped[UUID]
    goal_id: Mapped[UUID]
    is_focus: Mapped[bool] = mapped_column(Boolean, server_default="false")
    source: Mapped[LinkSource] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Measurement(UserOwned, Base):
    """The values of a measurement entry, in metric (constitution 6.2).

    `value` is a count of steps, hours of sleep or kilograms of body weight;
    absent when not known (1.1).
    """

    __tablename__ = "measurements"
    __table_args__ = (
        ForeignKeyConstraint(
            ["id", "user_id", "local_date"],
            ["entries.id", "entries.user_id", "entries.local_date"],
            ondelete="CASCADE",
            onupdate="CASCADE",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    kind: Mapped[MeasurementKind] = mapped_column(Text)
    local_date: Mapped[date] = mapped_column(Date)
    value: Mapped[Decimal | None] = mapped_column(Numeric)
    estimated: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default="{}")
