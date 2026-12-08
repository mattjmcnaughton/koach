"""Koach for Playwright, with T63's fake Open-Meteo in place of the real one.

`playwright.config.ts` serves this app, so no browser test reaches Open-Meteo
(constitution 5.6). The fake answers T63's synthetic places; a search for
"Outage" is the provider failing with a 500, so a test can show the provider
unavailable through the real route.

For the forecast on screen (T78) every day has 24 hours, as the real provider
sends: today turns wet two hours from now (11 pm at the latest), and the
third day is wet all day. "Stormfront" is a place whose forecast always fails,
so a test can show "Forecast not available" with a home city set.

A spec can pin Koach's clock (`seasons.now`) for its own requests with an
`X-Koach-Now` header holding an ISO instant, so a date-dependent spec reads the
same day whenever it runs; other specs, running at the same time, keep the
real clock.
"""

from contextvars import ContextVar
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import httpx

from koach.app import app as koach_app
from koach.domain.dates import local_date
from koach.services import seasons, weather
from tests.integration.test_weather import PLACES, FakeOpenMeteo

OUTAGE = "Outage"
STORMFRONT = {
    "id": 9000001,
    "name": "Stormfront",
    "latitude": 1.23,
    "longitude": 4.56,
    "admin1": "Synthetic County",
    "country": "United States",
}
PLACES.setdefault("Stormfront", [STORMFRONT])
WET_DAY = 2


def _hour(stamp: str, wet: bool, temperature: float) -> dict[str, Any]:
    return {
        "time": stamp,
        "precipitation_probability": 80 if wet else 10,
        "temperature_2m": temperature,
        "weather_code": 61 if wet else 3,
    }


class E2EOpenMeteo(FakeOpenMeteo):
    def handle(self, request: httpx.Request) -> httpx.Response:
        params = request.url.params
        if params.get("name") == OUTAGE:
            return httpx.Response(500, text="synthetic outage")
        if params.get("latitude") == str(STORMFRONT["latitude"]):
            return httpx.Response(500, text="synthetic outage")
        return super().handle(request)

    def forecast(self, time_zone: str) -> dict[str, Any]:
        payload = super().forecast(time_zone)
        now = seasons.now()
        today = local_date(now, time_zone)
        wet_from = int(now.astimezone(ZoneInfo(time_zone)).strftime("%H")) + 2
        hours = []
        for n in range(len(payload["daily"]["time"])):
            on = (today + timedelta(days=n)).isoformat()
            for h in range(24):
                wet = (n == 0 and h >= min(wet_from, 23)) or n == WET_DAY
                hours.append(_hour(f"{on}T{h:02d}:00", wet, 4.0 + h / 4))
        payload["hourly"] = {
            key: [hour[key] for hour in hours] for key in ("time", *weather.HOURLY)
        }
        return payload


weather.provider = weather.OpenMeteo(httpx.MockTransport(E2EOpenMeteo().handle))

_pinned: ContextVar[datetime | None] = ContextVar("pinned", default=None)
seasons.now = lambda: _pinned.get() or datetime.now(UTC)


async def app(scope, receive, send) -> None:
    """Koach, with the clock pinned for a request that sends `X-Koach-Now`."""
    headers = dict(scope.get("headers", ())) if scope["type"] == "http" else {}
    pinned = headers.get(b"x-koach-now")
    token = _pinned.set(datetime.fromisoformat(pinned.decode()) if pinned else None)
    try:
        await koach_app(scope, receive, send)
    finally:
        _pinned.reset(token)


__all__ = ["app"]
