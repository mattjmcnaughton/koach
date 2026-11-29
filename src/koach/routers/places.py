"""Place search for the home city (T63, R4 TDD 6.5, ADR 0013).

The person's route, from the browser; agents call the same service through the
catalog tool `search_places` (ADR 0008). The text goes to Open-Meteo from the
server, with nothing about the User.
"""

from typing import Annotated

from fastapi import APIRouter, Query, Response

from koach.dependencies import CurrentUserDep
from koach.dtos.weather import PlaceQuery, PlacesOut, place_out
from koach.services import weather

router = APIRouter(prefix="/api", tags=["weather"])


@router.get("/places")
async def search_places(
    _user: CurrentUserDep,
    response: Response,
    q: Annotated[PlaceQuery, Query()],
) -> PlacesOut:
    """Up to 5 places matching `q` (2 to 60 characters), each `{id, name, area}`.

    Set one as the home city with `PATCH /api/profile {home_place: {id, name}}`.
    `502 weather_unavailable` when the provider cannot be reached.
    """
    response.headers["Cache-Control"] = "no-store"
    return PlacesOut(places=[place_out(p) for p in await weather.search_places(q)])
