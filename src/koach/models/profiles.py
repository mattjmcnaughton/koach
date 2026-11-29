"""The profile: the time zone and units every date needs (D8, TDD 5.1), the
agent mode (D20, TDD 8), and the inputs of the calorie calculations (ACC-3,
R2 TDD 5.1), each absent until the person sets it (constitution 1.1).

Maintenance calories and the suggested target are never stored: they are
worked out on read (`domain/calories.py`, constitution 1.6).
"""

from datetime import date
from decimal import Decimal
from typing import Literal

from sqlalchemy import Date, Integer, Numeric, Text
from sqlalchemy.orm import Mapped, mapped_column

from koach.db import Base
from koach.domain.calories import ActivityLevel, Sex
from koach.models.base import UserOwned

Units = Literal["metric", "us"]
# How far agents may write (D20, TDD R2 6.2).
AgentMode = Literal["read_only", "ask_first", "apply_directly"]


class Profile(UserOwned, Base):
    """One live profile per User, created by the first sign-in that finds none."""

    __tablename__ = "profiles"

    time_zone: Mapped[str] = mapped_column(Text)
    units: Mapped[Units] = mapped_column(Text)
    agent_mode: Mapped[AgentMode] = mapped_column(Text, server_default="apply_directly")
    birth_date: Mapped[date | None] = mapped_column(Date)
    sex: Mapped[Sex | None] = mapped_column(Text)
    # Exact metric; entered in cm or in feet and inches (U9).
    height_cm: Mapped[Decimal | None] = mapped_column(Numeric)
    activity_level: Mapped[ActivityLevel | None] = mapped_column(Text)
    # kcal a day, signed: -500 eats 500 under maintenance.
    calorie_aim: Mapped[int | None] = mapped_column(Integer)
