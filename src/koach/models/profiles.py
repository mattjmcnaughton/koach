"""The profile: the time zone and units every date needs (D8, TDD 5.1), the
agent mode (D20, TDD 8), and the inputs of the calorie calculations (ACC-3,
R2 TDD 5.1), each absent until the person sets it (constitution 1.1), and the
home location forecasts are read for (R4 TDD 6.2, ADR 0013).

Maintenance calories and the suggested target are never stored: they are
worked out on read (`domain/calories.py`, constitution 1.6).
"""

from datetime import date, time
from decimal import Decimal
from typing import Literal

from sqlalchemy import BigInteger, Date, Integer, Numeric, Text, Time
from sqlalchemy.orm import Mapped, mapped_column

from koach.db import Base
from koach.domain.calories import ActivityLevel, Sex
from koach.domain.units import Units
from koach.domain.weather import Place
from koach.models.base import UserOwned

# How far agents may write (D20, TDD R2 6.2).
AgentMode = Literal["read_only", "ask_first", "apply_directly"]


class Profile(UserOwned, Base):
    """One live profile per User, created by the first sign-in that finds none."""

    __tablename__ = "profiles"

    time_zone: Mapped[str] = mapped_column(Text)
    units: Mapped[Units] = mapped_column(Text)
    agent_mode: Mapped[AgentMode] = mapped_column(Text, server_default="apply_directly")
    # Outside agents' own mode, over MCP (T80, ADR 0020); `agent_mode` is the
    # built-in agent's.
    external_agent_mode: Mapped[AgentMode] = mapped_column(
        Text, server_default="apply_directly"
    )
    birth_date: Mapped[date | None] = mapped_column(Date)
    sex: Mapped[Sex | None] = mapped_column(Text)
    # Exact metric; entered in cm or in feet and inches (U9).
    height_cm: Mapped[Decimal | None] = mapped_column(Numeric)
    activity_level: Mapped[ActivityLevel | None] = mapped_column(Text)
    # kcal a day, signed: -500 eats 500 under maintenance.
    calorie_aim: Mapped[int | None] = mapped_column(Integer)
    # The home location (D42): a searched place, never a device's position.
    # All five are set together or null together (a CHECK). The coordinates
    # are the provider's for the place, rounded to 0.01°; nothing else sets them.
    home_place_id: Mapped[int | None] = mapped_column(BigInteger)
    home_place_name: Mapped[str | None] = mapped_column(Text)
    # Admin area and country: "New York, United States".
    home_place_area: Mapped[str | None] = mapped_column(Text)
    home_latitude: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    home_longitude: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    # Reminder times (T79), local in `time_zone`; null is off. Only the person
    # sets them, in You › Reminders (PERSON_ONLY), so `edit_profile` can't.
    workout_reminder_at: Mapped[time | None] = mapped_column(Time)
    logging_reminder_at: Mapped[time | None] = mapped_column(Time)
    # Weeks after the person applies or declines a usual meal offer before the
    # same foods are offered again; null is never. Only the person sets it, in
    # You › Usual meals (PERSON_ONLY).
    usual_meal_back_off_weeks: Mapped[int | None] = mapped_column(
        Integer, server_default="12"
    )

    @property
    def home_place(self) -> Place | None:
        """The five home columns as one place, or None: they are set together."""
        if self.home_place_id is None:
            return None
        assert self.home_place_name is not None and self.home_place_area is not None
        assert self.home_latitude is not None and self.home_longitude is not None
        return Place(
            self.home_place_id,
            self.home_place_name,
            self.home_place_area,
            self.home_latitude,
            self.home_longitude,
        )

    @home_place.setter
    def home_place(self, place: Place | None) -> None:
        self.home_place_id = None if place is None else place.id
        self.home_place_name = None if place is None else place.name
        self.home_place_area = None if place is None else place.area
        self.home_latitude = None if place is None else place.latitude
        self.home_longitude = None if place is None else place.longitude
