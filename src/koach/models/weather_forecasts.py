"""The forecast cache: one per place and time zone, for 3 hours (R4 TDD 6.4).

Not User data: a weather model's cell is no one's, so there is no `user_id`
and no audit trigger, and two Users in one city share a row (ADR 0013).
"""

from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import DateTime, Numeric, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from koach.db import Base


class WeatherForecast(Base):
    __tablename__ = "weather_forecasts"

    # The key is the place and the zone its days are dated in.
    latitude: Mapped[Decimal] = mapped_column(Numeric(5, 2), primary_key=True)
    longitude: Mapped[Decimal] = mapped_column(Numeric(6, 2), primary_key=True)
    time_zone: Mapped[str] = mapped_column(Text, primary_key=True)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # Open-Meteo's `daily` and `hourly` blocks, metric, as it sent them.
    forecast: Mapped[dict[str, Any]] = mapped_column(JSONB)
