"""Place search and the forecast, through a fake Open-Meteo (T63, R4 TDD 6).

`FakeOpenMeteo` serves synthetic, recorded-shape responses over an
`httpx.MockTransport` and records every request, so tests read exactly what
left Koach. `test_home_location` and the T29 tour reuse it. The clock is
`seasons.now`, stepped by tests; nothing sleeps. One test marked `external`
calls the real API for a fixed public place, only with KOACH_EXTERNAL=1.
Synthetic data only.
"""

import json
import os
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

import httpx
import pytest
import structlog
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import (
    InMemorySpanExporter,
)

from koach.domain.dates import local_date
from koach.services import seasons, weather
from koach.telemetry import ScrubbingSpanExporter
from tests.integration import test_auth

_scalar = test_auth._scalar
_sign_in_settings = test_auth._sign_in_settings
app = test_auth.app
browsers = test_auth.browsers
sessions = test_auth.sessions

pytestmark = pytest.mark.anyio

# 05:41 in New York on Mon 30 Nov 2026.
MONDAY_MORNING = datetime(2026, 11, 30, 10, 41, tzinfo=UTC)
BROOKLYN = {"id": 5110302, "name": "Brooklyn"}
# Each search result as Open-Meteo's geocoding API returns it.
PLACES: dict[str, list[dict[str, Any]]] = {
    "Brooklyn": [
        {
            "id": 5110302,
            "name": "Brooklyn",
            "latitude": 40.6501,
            "longitude": -73.9496,
            "admin1": "New York",
            "country": "United States",
        },
        *[
            {
                "id": 4000 + n,
                "name": "Brooklyn",
                "latitude": 30.0 + n,
                "longitude": -80.0 - n,
                "admin1": f"Synthetic County {n}",
                "country": "United States",
            }
            for n in range(6)
        ],
    ],
    "Leeds": [
        {
            "id": 2644688,
            "name": "Leeds",
            "latitude": 53.79648,
            "longitude": -1.54785,
            "admin1": "England",
            "country": "United Kingdom",
        },
        {
            "id": 4067927,
            "name": "Leeds",
            "latitude": 33.54817,
            "longitude": -86.54444,
            "admin1": "Alabama",
            "country": "United States",
        },
    ],
}
FORECAST_PARAMS = {
    "daily": ",".join(weather.DAILY),
    "hourly": ",".join(weather.HOURLY),
    "forecast_days": "7",
}
# The provider sends six of the seven days asked for; the seventh reads null.
DAYS_SENT = 6
WET = 2  # The third day: rain all day.


class FakeOpenMeteo:
    """Open-Meteo's geocoding and forecast APIs, served from memory."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.fail: str | None = None  # "timeout", "500" or "garbage"

    def params(self, path: str) -> list[dict[str, str]]:
        return [dict(r.url.params) for r in self.requests if r.url.path == path]

    def forecasts(self) -> list[dict[str, str]]:
        return self.params("/v1/forecast")

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.fail == "timeout":
            raise httpx.ReadTimeout("synthetic timeout", request=request)
        if self.fail == "500":
            return httpx.Response(500, text="synthetic outage")
        if self.fail == "garbage":
            return httpx.Response(200, text="<html>not json</html>")
        if request.url.host == "geocoding-api.open-meteo.com":
            results = PLACES.get(request.url.params["name"])
            return httpx.Response(200, json={"results": results} if results else {})
        return httpx.Response(200, json=self.forecast(request.url.params["timezone"]))

    def forecast(self, time_zone: str) -> dict[str, Any]:
        today = local_date(seasons.now(), time_zone)
        dates = [(today + timedelta(days=n)).isoformat() for n in range(DAYS_SENT)]
        dry = {
            "weather_code": 0,
            "temperature_2m_max": 10.0,
            "temperature_2m_min": 2.0,
            "precipitation_sum": 0.0,
            "precipitation_probability_max": 5,
            "wind_speed_10m_max": 10.0,
            "wind_gusts_10m_max": 20.0,
        }
        wet = {
            "weather_code": 63,
            "temperature_2m_max": 7.5,
            "temperature_2m_min": 3.1,
            "precipitation_sum": 14.2,
            "precipitation_probability_max": 90,
            "wind_speed_10m_max": 24,
            "wind_gusts_10m_max": 48,
        }
        days = [wet if n == WET else dry for n in range(DAYS_SENT)]
        daily: dict[str, list[Any]] = {"time": dates}
        for name in weather.DAILY:
            daily[name] = [day[name] for day in days]
        # The fourth day's gusts are missing from the model run.
        daily["wind_gusts_10m_max"][3] = None
        wet_date = dates[WET]
        return {
            "latitude": 40.65,
            "longitude": -73.95,
            "timezone": time_zone,
            "daily_units": {"temperature_2m_max": "°C"},
            "daily": daily,
            "hourly": {
                "time": [f"{wet_date}T06:00", f"{wet_date}T07:00"],
                "precipitation_probability": [85, 80],
                "temperature_2m": [4.0, None],
                "weather_code": [63, 61],
            },
        }


def use_fake_open_meteo(monkeypatch) -> FakeOpenMeteo:
    """Serve `weather.provider` from a fake for the rest of the test."""
    fake = FakeOpenMeteo()
    monkeypatch.setattr(
        weather, "provider", weather.OpenMeteo(httpx.MockTransport(fake.handle))
    )
    return fake


@pytest.fixture
def open_meteo(monkeypatch) -> FakeOpenMeteo:
    return use_fake_open_meteo(monkeypatch)


class Clock:
    def __init__(self, now: datetime) -> None:
        self.now = now

    def advance(self, by: timedelta) -> None:
        self.now += by


@pytest.fixture
def clock(monkeypatch) -> Clock:
    held = Clock(MONDAY_MORNING)
    monkeypatch.setattr(seasons, "now", lambda: held.now)
    return held


async def at_home(browsers, username: str = "ada", place=BROOKLYN):
    browser = browsers()
    await browser.sign_in(username)
    set_home = await browser.koach.patch("/api/profile", json={"home_place": place})
    assert set_home.status_code == 200, set_home.text
    return browser, UUID((await browser.me()).json()["user_id"])


# --- place search -------------------------------------------------------------


async def test_a_search_returns_five_places_and_sends_only_the_text(
    browsers, open_meteo
):
    browser = browsers()
    await browser.sign_in("ada")
    found = await browser.koach.get("/api/places", params={"q": "Brooklyn"})
    assert found.status_code == 200, found.text
    places = found.json()["places"]
    assert len(places) == 5
    assert places[0] == {
        "id": 5110302,
        "name": "Brooklyn",
        "area": "New York, United States",
    }
    assert all(set(p) == {"id", "name", "area"} for p in places)
    [sent] = open_meteo.requests
    assert dict(sent.url.params) == {"name": "Brooklyn", "count": "5", "language": "en"}
    assert sent.headers["user-agent"] == "koach.mattjmcnaughton.com"

    nothing = await browser.koach.get("/api/places", params={"q": "Nowhereville"})
    assert nothing.json() == {"places": []}
    for q in ("B", "x" * 61):
        refused = await browser.koach.get("/api/places", params={"q": q})
        assert refused.status_code == 422, q
    assert len(open_meteo.requests) == 2


# --- the forecast -------------------------------------------------------------


async def test_the_request_carries_only_the_rounded_place_and_zone_and_is_cached(
    browsers, open_meteo, clock, owner_engine
):
    ada, _ = await at_home(browsers, "ada")
    first = await ada.koach.get("/api/weather")
    assert first.status_code == 200, first.text
    assert open_meteo.forecasts() == [
        {
            "latitude": "40.65",
            "longitude": "-73.95",
            "timezone": "America/New_York",
            **FORECAST_PARAMS,
        }
    ]
    assert first.json()["fetched_at"] == "2026-11-30T10:41:00Z"

    # Within 3 hours the cache answers; at 3 hours the provider does again.
    clock.advance(timedelta(hours=2, minutes=59))
    assert (await ada.koach.get("/api/weather")).status_code == 200
    assert len(open_meteo.forecasts()) == 1
    clock.advance(timedelta(minutes=1))
    again = await ada.koach.get("/api/weather")
    assert again.json()["fetched_at"] == "2026-11-30T13:41:00Z"
    assert len(open_meteo.forecasts()) == 2

    # Another User in the same city reads the same row, with no request.
    grace, _ = await at_home(browsers, "grace")
    assert (await grace.koach.get("/api/weather")).status_code == 200
    assert len(open_meteo.forecasts()) == 2
    assert await _scalar(owner_engine, "SELECT count(*) FROM weather_forecasts") == 1


async def test_a_forecast_cached_before_local_midnight_is_fetched_again_after(
    browsers, open_meteo, clock
):
    """Its days start yesterday, so it would show the last day as unknown."""
    clock.now = datetime(2026, 12, 1, 4, 30, tzinfo=UTC)  # 23:30 on 30 Nov
    ada, _ = await at_home(browsers, "ada")
    late = (await ada.koach.get("/api/weather")).json()
    assert late["days"][0]["date"] == "2026-11-30"
    clock.advance(timedelta(hours=1))  # 00:30 on 1 Dec, inside 3 hours
    after = (await ada.koach.get("/api/weather")).json()
    assert len(open_meteo.forecasts()) == 2
    assert after["days"][0]["date"] == "2026-12-01"
    assert after["days"][5]["high"] is not None


async def test_a_us_profile_reads_fahrenheit_inches_and_mph(
    browsers, open_meteo, clock
):
    ada, _ = await at_home(browsers, "ada")
    assert (await ada.koach.get("/api/profile")).json()["units"] == "us"
    read = (await ada.koach.get("/api/weather")).json()
    assert read["place"] == "Brooklyn, New York, United States"
    assert read["attribution"] == {
        "text": "Weather data by Open-Meteo.com",
        "url": "https://open-meteo.com/",
    }
    assert read["units"] == {"temperature": "°F", "rain": "in", "wind": "mph"}
    days = read["days"]
    assert [d["date"] for d in days] == [
        "2026-11-30",
        "2026-12-01",
        "2026-12-02",
        "2026-12-03",
        "2026-12-04",
        "2026-12-05",
        "2026-12-06",
    ]
    wet = days[WET]
    assert {k: wet[k] for k in wet if k != "hours"} == {
        "date": "2026-12-02",
        "summary": "Rain",
        "high": 45.5,
        "low": 37.6,
        "rain": 0.56,
        "rain_chance": 90,
        "wind": 14.9,
        "gusts": 29.8,
    }
    assert wet["hours"] == [
        {"time": "06:00", "rain_chance": 85, "temperature": 39.2, "summary": "Rain"},
        {
            "time": "07:00",
            "rain_chance": 80,
            "temperature": None,
            "summary": "Light rain",
        },
    ]
    # A dry day's 0 mm stays 0; a value the provider left out is null, not 0.
    assert days[0]["rain"] == 0.0
    assert days[3]["gusts"] is None
    assert days[6] == {
        "date": "2026-12-06",
        "summary": None,
        "high": None,
        "low": None,
        "rain": None,
        "rain_chance": None,
        "wind": None,
        "gusts": None,
        "hours": [],
    }

    metric = await ada.koach.patch("/api/profile", json={"units": "metric"})
    assert metric.status_code == 200
    read = (await ada.koach.get("/api/weather", params={"days": 3})).json()
    assert read["units"] == {"temperature": "°C", "rain": "mm", "wind": "km/h"}
    assert len(read["days"]) == 3
    wet = read["days"][WET]
    assert (wet["high"], wet["rain"], wet["wind"]) == (7.5, 14.2, 24.0)
    for days in (0, 8):
        refused = await ada.koach.get("/api/weather", params={"days": days})
        assert refused.status_code == 422


async def test_without_a_home_city_the_forecast_is_409(browsers, open_meteo, clock):
    browser = browsers()
    await browser.sign_in("ada")
    refused = await browser.koach.get("/api/weather")
    assert refused.status_code == 409
    assert refused.json()["error"]["code"] == "home_location_needed"
    assert refused.json()["error"]["message"] == (
        "Set your home city in You to use the forecast."
    )
    assert open_meteo.requests == []


@pytest.mark.parametrize("failure", ["timeout", "500", "garbage"])
async def test_a_failing_provider_is_502_unless_a_cache_younger_than_12_hours(
    failure, browsers, open_meteo, clock
):
    ada, _ = await at_home(browsers, "ada")
    assert (await ada.koach.get("/api/weather")).status_code == 200
    open_meteo.fail = failure

    # Past 3 hours it asks again, fails, and serves the 11-hour-old forecast.
    clock.advance(timedelta(hours=11, minutes=59))
    stale = await ada.koach.get("/api/weather")
    assert stale.status_code == 200, stale.text
    assert stale.json()["fetched_at"] == "2026-11-30T10:41:00Z"
    assert len(open_meteo.forecasts()) == 2

    # At 12 hours it never serves it.
    clock.advance(timedelta(minutes=1))
    refused = await ada.koach.get("/api/weather")
    assert refused.status_code == 502
    error = refused.json()["error"]
    assert error["code"] == "weather_unavailable"
    assert "synthetic" not in json.dumps(error)

    search = await ada.koach.get("/api/places", params={"q": "Brooklyn"})
    assert search.status_code == 502
    assert search.json()["error"]["code"] == "weather_unavailable"


async def test_no_span_or_log_holds_the_search_text_a_coordinate_or_the_place(
    browsers, app, app_engine, open_meteo, clock
):
    """Constitution 8.2 and R4 TDD 6.3, over a search, a set and a forecast."""
    exported, raw = InMemorySpanExporter(), InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(ScrubbingSpanExporter(exported)))
    # Unscrubbed, to show the search text was there for the scrubber.
    provider.add_span_processor(SimpleSpanProcessor(raw))
    FastAPIInstrumentor.instrument_app(app, tracer_provider=provider)
    sqlalchemy = SQLAlchemyInstrumentor()
    sqlalchemy.instrument(engine=app_engine.sync_engine, tracer_provider=provider)
    try:
        with structlog.testing.capture_logs() as logs:
            browser = browsers()
            await browser.sign_in("ada")
            found = await browser.koach.get("/api/places", params={"q": "Brooklyn"})
            assert found.status_code == 200
            await browser.koach.patch("/api/profile", json={"home_place": BROOKLYN})
            assert (await browser.koach.get("/api/weather")).status_code == 200
            assert (await browser.koach.get("/api/weather")).status_code == 200
    finally:
        sqlalchemy.uninstrument()
        FastAPIInstrumentor.uninstrument_app(app)

    def dumped(spans) -> str:
        return json.dumps(
            [
                {
                    "name": s.name,
                    "attributes": dict(s.attributes or {}),
                    "events": [dict(e.attributes or {}) for e in s.events],
                }
                for s in spans
            ],
            default=str,
        )

    spans = exported.get_finished_spans()
    assert any("/api/weather" in s.name for s in spans)
    assert "Brooklyn" in dumped(raw.get_finished_spans())
    traced = dumped(spans)
    weather_logs = [e for e in logs if e["event"].startswith("weather_")]
    assert {e["operation"] for e in weather_logs} == {
        "weather_search",
        "weather_forecast",
    }
    assert any(e["cached"] for e in weather_logs)
    logged = json.dumps(logs, default=str)
    for secret in ("Brooklyn", "New York", "40.65", "-73.95", "73.9496", "40.6501"):
        assert secret not in traced, secret
        assert secret not in logged, secret


@pytest.mark.external
@pytest.mark.skipif(
    os.environ.get("KOACH_EXTERNAL") != "1", reason="calls Open-Meteo; KOACH_EXTERNAL=1"
)
async def test_the_real_open_meteo_answers_for_a_public_place():
    real = weather.OpenMeteo()
    [paris, *_] = await real.search("Paris")
    assert (paris.id, paris.name) == (2988507, "Paris")
    assert paris.area.endswith(", France")
    assert (paris.latitude, paris.longitude) == (Decimal("48.85"), Decimal("2.35"))
    forecast = await real.forecast(paris, "Europe/Paris")
    assert len(forecast["daily"]["time"]) == 7
    assert set(weather.DAILY) <= set(forecast["daily"])
