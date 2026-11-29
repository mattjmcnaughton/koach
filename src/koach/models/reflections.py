"""Reflections: how the person's day went, as an entry kind (T45, TDD R2 5.3).

`reflections` is the child of `entries` for a reflection, keyed by the entry's
ID and following its User and date through a foreign key, as `measurements`
does (ADR 0006). A reflection needs only its date (constitution 1.8): each
rating is 1 to 5 or absent, and the note any length. A day may hold several,
since a reflection is a point in time.
"""

from datetime import date
from typing import Literal, get_args
from uuid import UUID

from sqlalchemy import ARRAY, Date, ForeignKeyConstraint, SmallInteger, Text
from sqlalchemy.orm import Mapped, mapped_column

from koach.db import Base
from koach.models.base import UserOwned

Rating = Literal["energy", "mood", "soreness", "stress", "sleep_quality"]
# Also the columns of `reflections` that can be estimates (D10): an agent may
# rate what the person described in words; the note is always theirs.
RATINGS: tuple[str, ...] = get_args(Rating)


class Reflection(UserOwned, Base):
    __tablename__ = "reflections"
    __table_args__ = (
        ForeignKeyConstraint(
            ["id", "user_id", "local_date"],
            ["entries.id", "entries.user_id", "entries.local_date"],
            ondelete="CASCADE",
            onupdate="CASCADE",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    local_date: Mapped[date] = mapped_column(Date)
    energy: Mapped[int | None] = mapped_column(SmallInteger)
    mood: Mapped[int | None] = mapped_column(SmallInteger)
    soreness: Mapped[int | None] = mapped_column(SmallInteger)
    stress: Mapped[int | None] = mapped_column(SmallInteger)
    sleep_quality: Mapped[int | None] = mapped_column(SmallInteger)
    note: Mapped[str | None] = mapped_column(Text)
    estimated: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default="{}")
