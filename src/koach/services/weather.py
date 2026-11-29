"""Weather: place search and forecasts from Open-Meteo (R4 TDD 6, D41, ADR 0013).

`OpenMeteo` is the only code that calls the provider, as `services/openrouter.py`
is for OpenRouter's key API. It follows no redirects, waits at most 5 seconds,
accepts only JSON of the shape below, and maps every failure to the fixed
`weather_unavailable` (502), never raising with the response in its message.

What leaves Koach (6.3): a search sends the text typed, `count=5` and
`language=en`; a forecast sends the stored coordinates, already rounded to
0.01°, and the profile's time zone. No User ID, no health data, no place name.
Logs record the operation, status, milliseconds and whether the cache answered,
never the text, coordinates or response (constitution 8.2).

Forecasts are cached by place and time zone in `weather_forecasts` for 3 hours,
with no User ID, and only while their first day is still today; when the
provider fails, a cached forecast younger than 12 hours is served instead, and
an older one never is (6.4).
"""

import time
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

import httpx
import structlog
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from koach.domain.dates import local_date
from koach.domain.weather import (
    DAILY,
    HOURLY,
    Forecast,
    Place,
    first_date,
    forecast_view,
    rounded_degrees,
)
from koach.errors import AppError
from koach.models.weather_forecasts import WeatherForecast
from koach.repositories.profiles import ProfileRepository
from koach.repositories.weather_forecasts import WeatherForecastRepository
from koach.services import seasons

log = structlog.get_logger(__name__)

SEARCH_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
USER_AGENT = "koach.mattjmcnaughton.com"
FORECAST_DAYS = 7
SEARCH_RESULTS = 5
FRESH = timedelta(hours=3)
STALE_LIMIT = timedelta(hours=12)


class WeatherUnavailableError(AppError):
    status_code = 502
    code = "weather_unavailable"

    def __init__(self) -> None:
        super().__init__("The weather service could not be reached. Try again later.")


class HomeLocationNeededError(AppError):
    status_code = 409
    code = "home_location_needed"

    def __init__(self) -> None:
        super().__init__("Set your home city in You to use the forecast.")


class PlaceNotFoundError(AppError):
    status_code = 422
    code = "place_not_found"

    def __init__(self) -> None:
        super().__init__("No place by that name has that ID. Search again.")


def _number_list(value: Any, length: int) -> bool:
    return (
        isinstance(value, list)
        and len(value) == length
        and all(
            v is None or (isinstance(v, int | float) and not isinstance(v, bool))
            for v in value
        )
    )


def _block(payload: dict[str, Any], key: str, variables: tuple[str, ...]) -> dict:
    """One of the forecast's `daily` or `hourly` blocks, checked; extras dropped.

    A variable the provider left out is absent and reads as null; anything
    else that does not fit is unreadable.
    """
    block = payload.get(key)
    if not isinstance(block, dict):
        raise WeatherUnavailableError()
    times = block.get("time")
    if not isinstance(times, list) or not all(isinstance(t, str) for t in times):
        raise WeatherUnavailableError()
    kept: dict[str, Any] = {"time": times}
    for name in variables:
        if name in block:
            if not _number_list(block[name], len(times)):
                raise WeatherUnavailableError()
            kept[name] = block[name]
    return kept


def _place(result: Any) -> Place:
    """One geocoding result, checked: an ID, a name, and coordinates on Earth."""
    if not isinstance(result, dict):
        raise WeatherUnavailableError()
    place_id, name = result.get("id"), result.get("name")
    latitude, longitude = result.get("latitude"), result.get("longitude")
    numbers = (latitude, longitude)
    if (
        not isinstance(place_id, int)
        or isinstance(place_id, bool)
        or not isinstance(name, str)
        or not name
        or not all(
            isinstance(n, int | float) and not isinstance(n, bool) for n in numbers
        )
    ):
        raise WeatherUnavailableError()
    latitude, longitude = rounded_degrees(latitude), rounded_degrees(longitude)
    # Out of range would fail the profile's CHECK with the place in the error.
    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        raise WeatherUnavailableError()
    area = ", ".join(
        part
        for part in (result.get("admin1"), result.get("country"))
        if isinstance(part, str) and part
    )
    return Place(place_id, name, area, latitude, longitude)


class OpenMeteo:
    """Open-Meteo's geocoding and forecast APIs; tests pass a fake transport."""

    def __init__(self, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.transport = transport

    async def _get(
        self, operation: str, url: str, params: dict[str, str | int]
    ) -> dict[str, Any]:
        started = time.monotonic()
        try:
            async with httpx.AsyncClient(
                transport=self.transport, timeout=5, follow_redirects=False
            ) as client:
                response = await client.get(
                    url, params=params, headers={"User-Agent": USER_AGENT}
                )
        except httpx.HTTPError:
            log.warning("weather_request_failed", operation=operation)
            raise WeatherUnavailableError() from None
        log.info(
            "weather_request",
            operation=operation,
            status=response.status_code,
            ms=round((time.monotonic() - started) * 1000),
            cached=False,
        )
        if response.status_code != 200:
            raise WeatherUnavailableError()
        try:
            payload = response.json()
        except ValueError:
            raise WeatherUnavailableError() from None
        if not isinstance(payload, dict):
            raise WeatherUnavailableError()
        return payload

    async def search(self, text: str) -> list[Place]:
        """Up to 5 places matching `text`."""
        payload = await self._get(
            "weather_search",
            SEARCH_URL,
            {"name": text, "count": SEARCH_RESULTS, "language": "en"},
        )
        # Open-Meteo leaves `results` out when nothing matches.
        results = payload.get("results", [])
        if not isinstance(results, list):
            raise WeatherUnavailableError()
        # At most 5, whatever the provider does with `count`.
        return [_place(result) for result in results[:SEARCH_RESULTS]]

    async def forecast(self, place: Place, time_zone: str) -> dict[str, Any]:
        """Seven days, metric (Open-Meteo's default units), daily and hourly."""
        payload = await self._get(
            "weather_forecast",
            FORECAST_URL,
            {
                "latitude": str(place.latitude),
                "longitude": str(place.longitude),
                "daily": ",".join(DAILY),
                "hourly": ",".join(HOURLY),
                "forecast_days": FORECAST_DAYS,
                "timezone": time_zone,
            },
        )
        return {
            "daily": _block(payload, "daily", DAILY),
            "hourly": _block(payload, "hourly", HOURLY),
        }


# The one adapter every route and tool uses; tests replace it.
provider = OpenMeteo()


async def search_places(text: str) -> list[Place]:
    """Up to 5 places matching `text`, from the provider (6.5)."""
    return await provider.search(text)


async def find_place(place_id: int, name: str) -> Place:
    """The place `name`'s search returns with ID `place_id`, so coordinates come
    only from the provider, never from a client or agent (D42)."""
    for place in await provider.search(name):
        if place.id == place_id:
            return place
    raise PlaceNotFoundError()


def _usable(
    cached: WeatherForecast | None, now: datetime, today: str, max_age: timedelta
) -> bool:
    return (
        cached is not None
        and now - cached.fetched_at < max_age
        and first_date(cached.forecast) == today
    )


async def read_weather(
    sessions: async_sessionmaker[AsyncSession], user_id: UUID, days: int
) -> Forecast:
    """The next `days` days at the home location, in the person's units."""
    now = seasons.now()
    async with sessions() as session:
        profile = await ProfileRepository(session, user_id).current()
        place = None if profile is None else profile.home_place
        if profile is None or place is None:
            raise HomeLocationNeededError()
        cached = await WeatherForecastRepository(session).get(place, profile.time_zone)
    today = local_date(now, profile.time_zone)
    if cached is not None and _usable(cached, now, today.isoformat(), FRESH):
        log.info("weather_forecast", operation="weather_forecast", cached=True)
        return forecast_view(
            place, cached.fetched_at, cached.forecast, today, days, profile.units
        )
    try:
        forecast = await provider.forecast(place, profile.time_zone)
    except WeatherUnavailableError:
        # A stale forecast dated from an earlier day still covers today on.
        if cached is None or now - cached.fetched_at >= STALE_LIMIT:
            raise
        log.info("weather_forecast", operation="weather_forecast", cached=True)
        return forecast_view(
            place, cached.fetched_at, cached.forecast, today, days, profile.units
        )
    async with sessions() as session, session.begin():
        await WeatherForecastRepository(session).store(
            place, profile.time_zone, now, forecast
        )
    return forecast_view(place, now, forecast, today, days, profile.units)
