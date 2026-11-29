"""Koach for Playwright, with T63's fake Open-Meteo in place of the real one.

`playwright.config.ts` serves this app, so no browser test reaches Open-Meteo
(constitution 5.6). The fake answers T63's synthetic places; a search for
"Outage" is the provider failing with a 500, so a test can show the provider
unavailable through the real route.
"""

import httpx

from koach.app import app
from koach.services import weather
from tests.integration.test_weather import FakeOpenMeteo

OUTAGE = "Outage"


class E2EOpenMeteo(FakeOpenMeteo):
    def handle(self, request: httpx.Request) -> httpx.Response:
        if request.url.params.get("name") == OUTAGE:
            return httpx.Response(500, text="synthetic outage")
        return super().handle(request)


weather.provider = weather.OpenMeteo(httpx.MockTransport(E2EOpenMeteo().handle))

__all__ = ["app"]
