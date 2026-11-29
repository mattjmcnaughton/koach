"""Off days: dates the person sets aside from the season (T42, TDD R2 5.2).

One live off day per User and date (U14). Clearing one soft-deletes it, and
setting the date again inserts a new row. No constraint can span this table
and `plan_items`, so setting an off day and planning on its date serialize on
a Postgres advisory lock per User and date (D26, repositories/off_days.py).
"""

from datetime import date, datetime

from sqlalchemy import Date, DateTime, func
from sqlalchemy.orm import Mapped, mapped_column

from koach.db import Base
from koach.models.base import UserOwned


class OffDay(UserOwned, Base):
    __tablename__ = "off_days"

    on_date: Mapped[date] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
