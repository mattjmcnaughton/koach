"""Home places and forecasts: rounding, units, WMO names and the days shown.

A home place is a searched place's published coordinates rounded to 0.01°,
about 1 km (R4 TDD 6.2, Q2 default). The forecast is fetched metric (°C, mm,
km/h; 6.4) and converted here with exact factors (constitution 6.2), then
rounded to what a forecast can mean: a tenth of a degree, of a millimetre, of a
km/h or mph, and a hundredth of an inch. A day or value the provider left out
stays `None`, never 0 (1.1).
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Literal

from koach.domain.units import Units

Quantity = Literal["temperature", "rain", "wind"]

# The variables a forecast asks for, as Open-Meteo names them (6.4).
DAILY = (
    "weather_code",
    "temperature_2m_max",
    "temperature_2m_min",
    "precipitation_sum",
    "precipitation_probability_max",
    "wind_speed_10m_max",
    "wind_gusts_10m_max",
)
HOURLY = ("precipitation_probability", "temperature_2m", "weather_code")
# CC BY 4.0: shown, linked, wherever a forecast shows (ADR 0013).
ATTRIBUTION = {
    "text": "Weather data by Open-Meteo.com",
    "url": "https://open-meteo.com/",
}

UNIT_NAMES: dict[Units, dict[Quantity, str]] = {
    "metric": {"temperature": "°C", "rain": "mm", "wind": "km/h"},
    "us": {"temperature": "°F", "rain": "in", "wind": "mph"},
}

_DEGREE_STEP = Decimal("0.01")
_INCH_MM = Decimal("25.4")
_MILE_KM = Decimal("1.609344")
_TENTH, _HUNDREDTH = Decimal("0.1"), Decimal("0.01")


@dataclass(frozen=True)
class Place:
    """A searched place, with its published coordinates rounded to 0.01°."""

    id: int
    name: str
    # Admin area and country: "New York, United States".
    area: str
    latitude: Decimal
    longitude: Decimal

    @property
    def label(self) -> str:
        """ "Brooklyn, New York, United States"."""
        return ", ".join(part for part in (self.name, self.area) if part)


def rounded_degrees(value: float | int | str) -> Decimal:
    """40.6501 is 40.65 and -73.9496 is -73.95; half a hundredth rounds away
    from zero."""
    return Decimal(str(value)).quantize(_DEGREE_STEP, rounding=ROUND_HALF_UP)


def _rounded(value: Decimal, step: Decimal) -> float:
    return float(value.quantize(step, rounding=ROUND_HALF_UP))


def in_units(
    value: float | int | None, quantity: Quantity, units: Units
) -> float | None:
    """A metric forecast value in `units`: 7.5 °C is 45.5 °F, 14.2 mm is 0.56 in,
    24 km/h is 14.9 mph."""
    if value is None:
        return None
    exact = Decimal(str(value))
    if units == "us":
        if quantity == "temperature":
            return _rounded(exact * 9 / 5 + 32, _TENTH)
        if quantity == "rain":
            return _rounded(exact / _INCH_MM, _HUNDREDTH)
        return _rounded(exact / _MILE_KM, _TENTH)
    return _rounded(exact, _TENTH)


# WMO weather interpretation codes, as Open-Meteo documents them.
_WMO: dict[int, str] = {
    0: "Clear",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Freezing fog",
    51: "Light drizzle",
    53: "Drizzle",
    55: "Heavy drizzle",
    56: "Light freezing drizzle",
    57: "Freezing drizzle",
    61: "Light rain",
    63: "Rain",
    65: "Heavy rain",
    66: "Light freezing rain",
    67: "Freezing rain",
    71: "Light snow",
    73: "Snow",
    75: "Heavy snow",
    77: "Snow grains",
    80: "Light showers",
    81: "Showers",
    82: "Heavy showers",
    85: "Snow showers",
    86: "Heavy snow showers",
    95: "Thunderstorm",
    96: "Thunderstorm with hail",
    99: "Thunderstorm with heavy hail",
}


def summary(code: float | None) -> str | None:
    """A WMO code's plain name; `None` for none or a code the table lacks."""
    return None if code is None else _WMO.get(int(code))


# --- the days shown -----------------------------------------------------------


@dataclass(frozen=True)
class Hour:
    time: str
    rain_chance: int | None
    temperature: float | None
    summary: str | None


@dataclass(frozen=True)
class Day:
    date: date
    summary: str | None
    high: float | None
    low: float | None
    rain: float | None
    rain_chance: int | None
    wind: float | None
    gusts: float | None
    hours: list[Hour]


@dataclass(frozen=True)
class Forecast:
    place: str
    fetched_at: datetime
    days: list[Day]
    units: dict[Quantity, str]
    attribution: dict[str, str]


def _rows(block: dict[str, list[Any]], variables: tuple[str, ...]) -> list[dict]:
    """A block of parallel lists as one dict per time; a variable left out is
    None in every row."""
    times = block["time"]
    columns = {v: block.get(v, [None] * len(times)) for v in variables}
    return [
        {"time": stamp, **{v: columns[v][i] for v in variables}}
        for i, stamp in enumerate(times)
    ]


def _chance(value: float | None) -> int | None:
    return None if value is None else round(value)


def first_date(forecast: dict[str, Any]) -> str | None:
    """The first day a cached forecast holds, as Open-Meteo dated it."""
    times = forecast["daily"]["time"]
    return times[0] if times else None


def forecast_view(
    place: Place,
    fetched_at: datetime,
    forecast: dict[str, Any],
    today: date,
    days: int,
    units: Units,
) -> Forecast:
    """`days` days from `today`, in `units`; a day or value left out is null."""
    daily = {row["time"]: row for row in _rows(forecast["daily"], DAILY)}
    hours_on: dict[str, list[Hour]] = {}
    for row in _rows(forecast["hourly"], HOURLY):
        day, _, clock = row["time"].partition("T")
        hours_on.setdefault(day, []).append(
            Hour(
                time=clock[:5],
                rain_chance=_chance(row["precipitation_probability"]),
                temperature=in_units(row["temperature_2m"], "temperature", units),
                summary=summary(row["weather_code"]),
            )
        )
    shown = []
    for offset in range(days):
        on = (today + timedelta(days=offset)).isoformat()
        row = daily.get(on, dict.fromkeys(DAILY))
        shown.append(
            Day(
                date=date.fromisoformat(on),
                summary=summary(row["weather_code"]),
                high=in_units(row["temperature_2m_max"], "temperature", units),
                low=in_units(row["temperature_2m_min"], "temperature", units),
                rain=in_units(row["precipitation_sum"], "rain", units),
                rain_chance=_chance(row["precipitation_probability_max"]),
                wind=in_units(row["wind_speed_10m_max"], "wind", units),
                gusts=in_units(row["wind_gusts_10m_max"], "wind", units),
                hours=hours_on.get(on, []),
            )
        )
    return Forecast(
        place=place.label,
        fetched_at=fetched_at,
        days=shown,
        units=UNIT_NAMES[units],
        attribution=ATTRIBUTION,
    )
