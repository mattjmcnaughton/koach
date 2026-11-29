"""Place search and forecast DTOs (R4 TDD 6.4, 6.5).

Forecast values are in the person's units, named by `units`; a day or value
the provider left out is `null`, never 0 (constitution 1.1).
"""

from datetime import date, datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from koach.domain.weather import Forecast, Place

PlaceQuery = Annotated[str, Field(min_length=2, max_length=60)]
ForecastDays = Annotated[int, Field(ge=1, le=7)]


class PlaceOut(BaseModel):
    """A place: the provider's ID, its name, and its admin area and country."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    area: str


def place_out(place: Place) -> PlaceOut:
    return PlaceOut.model_validate(place)


class PlacesOut(BaseModel):
    places: list[PlaceOut]


class HomePlaceIn(BaseModel):
    """A place a search returned: its ID and the name searched for it.

    The server searches `name` again and takes its coordinates from the result
    with this ID, so no client sends coordinates (D42).
    """

    model_config = ConfigDict(extra="forbid")

    id: Annotated[int, Field(gt=0)]
    name: PlaceQuery


class HourOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    time: str
    rain_chance: int | None
    temperature: float | None
    summary: str | None


class DayOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    date: date
    summary: str | None
    high: float | None
    low: float | None
    # Rain amount in `units.rain`; wind and gusts in `units.wind`.
    rain: float | None
    rain_chance: int | None
    wind: float | None
    gusts: float | None
    hours: list[HourOut]


class AttributionOut(BaseModel):
    text: str
    url: str


class UnitsOut(BaseModel):
    temperature: str
    rain: str
    wind: str


class ForecastOut(BaseModel):
    """The forecast at the home city: shown with its attribution (CC BY 4.0)."""

    model_config = ConfigDict(from_attributes=True)

    place: str
    fetched_at: datetime
    attribution: AttributionOut
    days: list[DayOut]
    units: UnitsOut


def forecast_out(forecast: Forecast) -> ForecastOut:
    return ForecastOut.model_validate(forecast)
