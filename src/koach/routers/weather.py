"""The forecast at the home city (T63, R4 TDD 6.4, ADR 0013).

The person's route, from the browser; agents call the same service through the
catalog tool `read_weather` (ADR 0008).
"""

from typing import Annotated

from fastapi import APIRouter, Query, Response

from koach.dependencies import CurrentUserDep, Sessions
from koach.dtos.weather import ForecastDays, ForecastOut, forecast_out
from koach.services import weather

router = APIRouter(prefix="/api", tags=["weather"])


@router.get("/weather")
async def read_weather(
    user: CurrentUserDep,
    sessions: Sessions,
    response: Response,
    days: Annotated[ForecastDays, Query()] = 7,
) -> ForecastOut:
    """The next `days` days (1 to 7) from today, in the person's units.

    A day or value the provider left out is `null`, never 0. `409
    home_location_needed` without a home city; `502 weather_unavailable` with
    the provider down and no forecast cached in the last 12 hours.
    """
    response.headers["Cache-Control"] = "no-store"
    return forecast_out(await weather.read_weather(sessions, user.user_id, days))
