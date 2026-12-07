"""Reports: the person's one-line notes about Koach itself (issue #34, ADR 0022).

A Report belongs to the User who filed it, like any of their data (constitution
5.1): it holds the note, the screen's name and its route, and nothing else.
It is not health data and counts toward nothing. Filed reports are never
changed; koach_app may only insert and read them.
"""

from datetime import datetime

from sqlalchemy import DateTime, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from koach.db import Base
from koach.models.base import UserOwned


class Report(UserOwned, Base):
    __tablename__ = "reports"

    note: Mapped[str] = mapped_column(Text)
    screen: Mapped[str] = mapped_column(Text)
    route: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
