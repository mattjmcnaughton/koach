"""The forecast cache, by place and time zone (R4 TDD 6.4).

Not User data, so not a `UserRepository`: a row has no User, and two Users in
one city read the same one.
"""

from datetime import datetime
from typing import Any

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from koach.domain.weather import Place
from koach.models.weather_forecasts import WeatherForecast


class WeatherForecastRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, place: Place, time_zone: str) -> WeatherForecast | None:
        return await self.session.get(
            WeatherForecast, (place.latitude, place.longitude, time_zone)
        )

    async def store(
        self,
        place: Place,
        time_zone: str,
        fetched_at: datetime,
        forecast: dict[str, Any],
    ) -> None:
        """Insert, or replace what two readers fetched at once: the later wins."""
        await self.session.execute(
            insert(WeatherForecast)
            .values(
                latitude=place.latitude,
                longitude=place.longitude,
                time_zone=time_zone,
                fetched_at=fetched_at,
                forecast=forecast,
            )
            .on_conflict_do_update(
                index_elements=["latitude", "longitude", "time_zone"],
                set_={"fetched_at": fetched_at, "forecast": forecast},
            )
        )
