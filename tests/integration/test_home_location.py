"""The home city on the profile (T63, R4 TDD 6.2, 6.5, D42, ADR 0013).

Coordinates only ever come from the provider's search result, rounded to
0.01°; a client or agent cannot send them. Agents set the home city through
`edit_profile` as the agent mode allows, and read places and the forecast in
every mode. Synthetic data only, through the fake Open-Meteo.
"""

from decimal import Decimal
from uuid import UUID

import pytest
from sqlalchemy import text

from tests.integration import test_auth, test_mcp, test_weather
from tests.integration.test_weather import BROOKLYN

_scalar = test_auth._scalar
_sign_in_settings = test_auth._sign_in_settings
app = test_auth.app
browsers = test_auth.browsers
sessions = test_auth.sessions
served = test_mcp.served
agents = test_mcp.agents
open_meteo = test_weather.open_meteo
clock = test_weather.clock

pytestmark = pytest.mark.anyio

HOME = (
    "SELECT home_place_id, home_place_name, home_place_area, home_latitude,"
    " home_longitude FROM profiles WHERE user_id = :u"
)
AUDITED = "SELECT count(*) FROM audit_log WHERE table_name = 'profiles'"
LEEDS = {"id": 2644688, "name": "Leeds"}


async def _home(owner_engine, user_id: UUID):
    async with owner_engine.connect() as connection:
        return tuple((await connection.execute(text(HOME), {"u": user_id})).one())


async def test_setting_the_home_city_stores_the_rounded_place_once(
    browsers, open_meteo, owner_engine
):
    browser = browsers()
    await browser.sign_in("ada")
    user_id = UUID((await browser.me()).json()["user_id"])
    assert (await browser.koach.get("/api/profile")).json()["home_place"] is None

    before = await _scalar(owner_engine, AUDITED)
    changed = await browser.koach.patch("/api/profile", json={"home_place": BROOKLYN})
    assert changed.status_code == 200, changed.text
    assert changed.json()["home_place"] == {
        "id": 5110302,
        "name": "Brooklyn",
        "area": "New York, United States",
    }
    # The provider's 40.6501, -73.9496, rounded to about 1 km.
    assert await _home(owner_engine, user_id) == (
        5110302,
        "Brooklyn",
        "New York, United States",
        Decimal("40.65"),
        Decimal("-73.95"),
    )
    # The audit log records the change, as for the rest of the profile.
    assert await _scalar(owner_engine, AUDITED) == before + 1

    again = await browser.koach.patch("/api/profile", json={"home_place": BROOKLYN})
    assert again.json() == changed.json()
    assert await _scalar(owner_engine, AUDITED) == before + 1

    # Leeds' ID with Brooklyn's name: that search has no such result.
    mismatched = await browser.koach.patch(
        "/api/profile", json={"home_place": {"id": LEEDS["id"], "name": "Brooklyn"}}
    )
    assert mismatched.status_code == 422
    assert mismatched.json()["error"]["code"] == "place_not_found"
    for body in (
        {"latitude": 51.5, "longitude": -0.12},
        {"home_place": {**BROOKLYN, "latitude": 51.5, "longitude": -0.12}},
        {"home_place": {"name": "Brooklyn"}},
        {"home_place": {"id": BROOKLYN["id"], "name": "B"}},
    ):
        refused = await browser.koach.patch("/api/profile", json=body)
        assert refused.status_code == 422, body
        assert refused.json()["error"]["code"] == "validation_failed", body
    assert await _scalar(owner_engine, AUDITED) == before + 1

    # Another field left out keeps the home city.
    units = await browser.koach.patch("/api/profile", json={"units": "metric"})
    assert units.json()["home_place"] == changed.json()["home_place"]

    cleared = await browser.koach.patch("/api/profile", json={"home_place": None})
    assert cleared.json()["home_place"] is None
    assert await _home(owner_engine, user_id) == (None,) * 5


async def test_agents_read_in_every_mode_and_set_the_home_city_as_the_mode_allows(
    browsers, agents, open_meteo, clock, owner_engine
):
    browser, user_id, created = await test_mcp._key(browsers)
    agent = agents(created["key"])

    async def mode(value: str) -> None:
        changed = await browser.koach.put(
            "/api/agent-mode/external", json={"external_agent_mode": value}
        )
        assert changed.status_code == 200, changed.text

    # Read only: both reads work; setting the home city is refused.
    await mode("read_only")
    found = await agent.call("search_places", {"q": "Leeds"})
    assert found["isError"] is False
    # GeoNames' words reach the model as data (constitution 4.3).
    assert found["structuredContent"]["places"][0] == {
        "id": 2644688,
        "name": {"untrusted_text": "Leeds"},
        "area": {"untrusted_text": "England, United Kingdom"},
    }
    needed = await agent.call("read_weather", {})
    assert needed["isError"] is True
    assert needed["content"][0]["text"].startswith("home_location_needed")
    refused = await agent.call("edit_profile", {"home_place": LEEDS})
    assert refused["isError"] is True
    assert refused["content"][0]["text"].startswith("agent_mode_read_only")
    assert await _home(owner_engine, user_id) == (None,) * 5

    # Ask first: drafted as an offer with the server's line; nothing is set.
    await mode("ask_first")
    drafted = await agent.call("edit_profile", {"home_place": LEEDS})
    assert drafted["isError"] is False, drafted
    offer = (
        await browser.koach.get(
            f"/api/offers/{drafted['structuredContent']['offer_id']}"
        )
    ).json()
    assert [line["line"] for line in offer["lines"]] == [
        "Set home city to \u201cLeeds, England, United Kingdom\u201d"
    ]
    assert await _home(owner_engine, user_id) == (None,) * 5
    applied = await browser.koach.post(f"/api/offers/{offer['id']}/apply")
    assert applied.status_code == 200, applied.text
    assert (await _home(owner_engine, user_id))[:3] == (
        2644688,
        "Leeds",
        "England, United Kingdom",
    )

    # Apply directly: it runs, and the forecast reads for the new city.
    await mode("apply_directly")
    moved = await agent.call("edit_profile", {"home_place": BROOKLYN})
    assert moved["isError"] is False, moved
    assert moved["structuredContent"]["home_place"]["name"] == {
        "untrusted_text": "Brooklyn"
    }
    forecast = await agent.call("read_weather", {"days": 2})
    assert forecast["isError"] is False, forecast
    assert forecast["structuredContent"]["place"] == {
        "untrusted_text": "Brooklyn, New York, United States"
    }
    assert len(forecast["structuredContent"]["days"]) == 2
    [sent] = open_meteo.forecasts()
    assert (sent["latitude"], sent["longitude"]) == ("40.65", "-73.95")

    # With another field, and removing it: each named in one line.
    await mode("ask_first")
    lines = []
    for change in (
        {"units": "metric", "home_place": LEEDS},
        {"home_place": None},
    ):
        offered = await agent.call("edit_profile", change)
        assert offered["isError"] is False, offered
        offer_id = offered["structuredContent"]["offer_id"]
        read = (await browser.koach.get(f"/api/offers/{offer_id}")).json()
        lines += [line["line"] for line in read["lines"]]
        await browser.koach.post(f"/api/offers/{offer_id}/decline")
    assert lines == [
        "Profile: units to metric; set home city to"
        " \u201cLeeds, England, United Kingdom\u201d",
        "Remove home city",
    ]


async def test_delete_all_my_data_clears_the_home_city_and_the_cache_keeps_no_user(
    browsers, open_meteo, clock, owner_engine
):
    browser, user_id = await test_weather.at_home(browsers, "ada")
    assert (await browser.koach.get("/api/weather")).status_code == 200
    deleted = await browser.koach.post("/api/delete-all-my-data")
    assert deleted.status_code == 200, deleted.text
    assert (
        await _scalar(
            owner_engine, "SELECT count(*) FROM profiles WHERE user_id = :u", u=user_id
        )
        == 0
    )
    columns = await _scalar(
        owner_engine,
        "SELECT string_agg(column_name, ',' ORDER BY column_name)"
        " FROM information_schema.columns WHERE table_name = 'weather_forecasts'",
    )
    assert columns == "fetched_at,forecast,latitude,longitude,time_zone"
