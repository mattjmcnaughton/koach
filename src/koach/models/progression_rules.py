"""Progression rules: the person's words for how to progress (T50, TDD R2 5.6).

Exactly one scope is set: an activity type (kept across seasons, set in You),
a system (for that system's season, SEA-9), or an exercise in a workout
template. Each scope has at most one live rule. The text is the person's, at
most 1,000 characters; the agent follows it and names it (AGT-15), and there is
no rules engine (D30).
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKeyConstraint, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from koach.db import Base
from koach.domain.training import ActivityType
from koach.models.base import UserOwned


class ProgressionRule(UserOwned, Base):
    __tablename__ = "progression_rules"
    __table_args__ = (
        ForeignKeyConstraint(
            ["system_id", "user_id"],
            ["systems.id", "systems.user_id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["workout_exercise_id", "user_id"],
            ["workout_exercises.id", "workout_exercises.user_id"],
            ondelete="CASCADE",
        ),
    )

    activity_type: Mapped[ActivityType | None] = mapped_column(Text)
    system_id: Mapped[UUID | None] = mapped_column()
    workout_exercise_id: Mapped[UUID | None] = mapped_column()
    text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
