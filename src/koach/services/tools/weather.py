"""Weather tools: place search and the forecast (T63, R4 TDD 6.5, D47).

Both are reads, so every agent may call them in every agent mode, the built-in
agent and connected ones alike (AGT-21). Setting the home city is a profile
write through `edit_profile`.

Place names and areas come from GeoNames, which anyone may edit, so they reach
the model as `UntrustedText` (constitution 4.3), here and in the profile.
"""

from pydantic import BaseModel

from koach.dtos.weather import ForecastDays, ForecastOut, PlaceOut, PlaceQuery
from koach.services import weather
from koach.services.tools import (
    CatalogTool,
    ToolCallContext,
    ToolInput,
    ToolOutcome,
    UntrustedText,
)


class PlaceReply(PlaceOut):
    name: UntrustedText
    area: UntrustedText


class PlacesReply(BaseModel):
    places: list[PlaceReply]


class ForecastReply(ForecastOut):
    place: UntrustedText


class SearchPlacesIn(ToolInput):
    q: PlaceQuery


async def _search_places(_: ToolCallContext, body: SearchPlacesIn) -> ToolOutcome:
    places = await weather.search_places(body.q)
    return ToolOutcome(
        reply=PlacesReply(places=[PlaceReply.model_validate(p) for p in places]),
        result={"read": "places", "count": len(places)},
    )


class ReadWeatherIn(ToolInput):
    days: ForecastDays = 7


async def _read_weather(context: ToolCallContext, body: ReadWeatherIn) -> ToolOutcome:
    forecast = await weather.read_weather(
        context.sessions, context.actor.user_id, body.days
    )
    return ToolOutcome(
        reply=ForecastReply.model_validate(forecast),
        result={"read": "weather", "days": body.days},
    )


WEATHER_TOOLS: tuple[CatalogTool, ...] = (
    CatalogTool(
        name="search_places",
        description=(
            "Find a city, town or district by name (2 to 60 characters), for the "
            "person's home city: up to 5 results, each {id, name, area}. Set one "
            "with edit_profile's home_place {id, name}, passing the name you "
            "searched; when several match, ask the person which."
        ),
        operation="GET /api/places",
        input=SearchPlacesIn,
        run=_search_places,
        writes=False,
    ),
    CatalogTool(
        name="read_weather",
        description=(
            "The forecast at the person's home city for the next days (1 to 7, "
            "default 7) from today: each day's summary, high, low, rain amount, "
            "rain chance (%), wind and gusts, and hourly rain chance, temperature "
            "and summary, in the person's units (see units). A value the "
            "forecast lacks is null, not 0. Fails home_location_needed without a "
            "home city. Credit 'Weather data by Open-Meteo.com' when you quote it."
        ),
        operation="GET /api/weather",
        input=ReadWeatherIn,
        run=_read_weather,
        writes=False,
    ),
)
