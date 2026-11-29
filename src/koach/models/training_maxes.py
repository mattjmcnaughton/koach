"""Training maxes: the person's own number for an exercise, from a date (T47, TRN-7a).

Never an estimate, so there is no `estimated` column (constitution 1.6). One
live row per exercise and date; its ID derives from both, so setting a date
again updates it. Loads are in kg, exactly (U9).
"""

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import Date, DateTime, ForeignKeyConstraint, Numeric, func
from sqlalchemy.orm import Mapped, mapped_column

from koach.db import Base
from koach.models.base import UserOwned


class TrainingMax(UserOwned, Base):
    __tablename__ = "training_maxes"
    __table_args__ = (
        ForeignKeyConstraint(
            ["exercise_id", "user_id"],
            ["exercises.id", "exercises.user_id"],
            ondelete="CASCADE",
        ),
    )

    exercise_id: Mapped[UUID] = mapped_column()
    effective_from: Mapped[date] = mapped_column(Date)
    load_kg: Mapped[Decimal] = mapped_column(Numeric)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
