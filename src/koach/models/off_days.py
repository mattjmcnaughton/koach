"""Off days: dates the person sets aside from the season (T42, TDD R2 5.2).

One live row per User and date (U14). `off` is true for an off day; false
makes a weekly off day an ordinary date (domain/off_days.py). Clearing one
soft-deletes it, and setting the date again inserts a new row. No constraint
can span this table and `plan_items`, so setting an off day and planning on its
date serialize on a Postgres advisory lock per User and date (D26,
repositories/off_days.py).

Weekly off days are rules: the weekdays (1 = Monday) that are off days from
`starts_on` until a later rule. One live rule per User and start date;
changing it again the same day replaces that day's.
"""

from datetime import date, datetime

from sqlalchemy import ARRAY, Boolean, Date, DateTime, Integer, func
from sqlalchemy.orm import Mapped, mapped_column

from koach.db import Base
from koach.models.base import UserOwned


class OffDay(UserOwned, Base):
    __tablename__ = "off_days"

    on_date: Mapped[date] = mapped_column(Date)
    off: Mapped[bool] = mapped_column(Boolean, server_default="true")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class WeeklyOffDays(UserOwned, Base):
    __tablename__ = "weekly_off_days"

    starts_on: Mapped[date] = mapped_column(Date)
    weekdays: Mapped[list[int]] = mapped_column(ARRAY(Integer))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
