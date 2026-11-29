"""Other seasons with their goals and status (T54, SEA-10, TDD R2 Q14).

Three seasons, one current, recorded through the real Keycloak sign-in as the
person does. The clock reads 12:00 in New York on Wed 25 Nov 2026. A goal's
status in the list reads as of its season's end date once that has passed,
otherwise today, so each season holds a value that would change its goal's
status if it were read as of the other day.
"""

from datetime import date
from decimal import Decimal
from uuid import UUID

import pytest

from koach.services.tools import UNTRUSTED_KEY, call_tool
from tests.integration import test_auth
from tests.integration.test_goal_values import FIVE_K, _add_goal, _value, _weigh_in
from tests.integration.test_seasons import (
    WEDNESDAY,
    _agent,
    _ok,
    _season,
    _signed_in,
    _turn,
    _wednesday,  # noqa: F401  (the clock, autouse)
)

_scalar = test_auth._scalar
_sign_in_settings = test_auth._sign_in_settings
app = test_auth.app
browsers = test_auth.browsers
sessions = test_auth.sessions

pytestmark = pytest.mark.anyio

SUMMER_START, SUMMER_END = date(2026, 6, 1), date(2026, 8, 31)
AUTUMN_START, AUTUMN_END = date(2026, 10, 1), date(2026, 12, 31)
WINTER_START = date(2026, 11, 2)


async def _three_seasons(ada) -> dict[str, dict]:
    """Summer (ended), Autumn (running, not current) and Winter (current)."""
    summer = await _season(ada, False, "Summer base", SUMMER_START, SUMMER_END)
    autumn = await _season(ada, False, "Autumn 5 km", AUTUMN_START, AUTUMN_END)
    winter = await _season(ada, True, "Winter strength", WINTER_START)
    started = {"started_on": SUMMER_START.isoformat()}
    # Summer's 5 km: 26 min in August, then 24.5 min after the season ended,
    # which would reach it if read as of today.
    run = await _add_goal(ada, summer["id"], **FIVE_K, **started)
    await _ok(await _value(ada, run["id"], date(2026, 8, 15), "26"))
    await _ok(await _value(ada, run["id"], date(2026, 9, 10), "24.5"))
    # Summer's body weight: 77 kg on 20 Aug holds it; 80 kg yesterday would
    # have it slipped as of today. Removed today, after Summer ended, it stays.
    weight = await _add_goal(ada, summer["id"], end_date=None, **started)
    await _weigh_in(ada, date(2026, 8, 20), "77")
    await _weigh_in(ada, date(2026, 11, 24), "80")
    await _ok(await ada.koach.delete(f"/api/goals/{weight['id']}"))
    # Autumn runs until December, so its 5 km reads as of today: reached
    # yesterday, after a slower October.
    fall = await _add_goal(
        ada, autumn["id"], **FIVE_K, started_on=AUTUMN_START.isoformat()
    )
    await _ok(await _value(ada, fall["id"], date(2026, 10, 10), "26"))
    await _ok(await _value(ada, fall["id"], date(2026, 11, 24), "24.5"))
    # Winter has one goal, and one removed today, which the list leaves out.
    await _add_goal(ada, winter["id"], **{**FIVE_K, "title": "5 km in 24 minutes"})
    gone = await _add_goal(ada, winter["id"], **{**FIVE_K, "title": "Removed"})
    await _ok(await ada.koach.delete(f"/api/goals/{gone['id']}"))
    return {"summer": summer, "autumn": autumn, "winter": winter}


def _by_name(listed: dict) -> dict[str, dict]:
    return {s["name"]: s for s in listed["seasons"]}


def _goals(season: dict) -> list[tuple]:
    return [
        (
            g["goal"]["title"],
            g["status"]["state"],
            g["status"]["as_of"],
            g["status"]["value"] and Decimal(g["status"]["value"]["value"]),
        )
        for g in season["goals"]
    ]


async def test_other_seasons_list_their_goals_as_of_their_end_or_today(browsers):
    ada, _ = await _signed_in(browsers)
    await _three_seasons(ada)

    listed = await _ok(await ada.koach.get("/api/seasons"))
    assert [(s["name"], s["current"]) for s in listed["seasons"]] == [
        ("Winter strength", True),
        ("Autumn 5 km", False),
        ("Summer base", False),
    ]
    found = _by_name(listed)
    summer, autumn = found["Summer base"], found["Autumn 5 km"]
    assert (summer["starts_on"], summer["ends_on"], summer["as_of"]) == (
        "2026-06-01",
        "2026-08-31",
        "2026-08-31",
    )
    assert _goals(summer) == [
        ("5 km in 25 minutes", "not_yet", "2026-08-31", Decimal(26)),
        ("Body weight 75 to 78 kg", "holding", "2026-08-31", Decimal(77)),
    ]
    assert autumn["as_of"] == WEDNESDAY.isoformat()
    assert _goals(autumn) == [
        ("5 km in 25 minutes", "reached", "2026-11-25", Decimal("24.5")),
    ]
    # The removed goal is gone; the current season's goal reads as of today.
    assert _goals(found["Winter strength"]) == [
        ("5 km in 24 minutes", "not_yet", "2026-11-25", None),
    ]


async def test_making_one_current_from_the_list_changes_only_which_is_current(
    browsers, owner_engine
):
    ada, ada_id = await _signed_in(browsers)
    made = await _three_seasons(ada)
    before = _by_name(await _ok(await ada.koach.get("/api/seasons")))
    audited = (
        "SELECT count(*) FROM audit_log WHERE user_id = :u AND table_name <> 'seasons'"
    )
    other_writes = await _scalar(owner_engine, audited, u=ada_id)

    summer = made["summer"]["id"]
    await _ok(await ada.koach.post(f"/api/seasons/{summer}/make-current"))

    after = _by_name(await _ok(await ada.koach.get("/api/seasons")))
    assert {n: s["current"] for n, s in after.items()} == {
        "Winter strength": False,
        "Autumn 5 km": False,
        "Summer base": True,
    }
    # Nothing ends, no date moves and no goal's status changes (R1 D11).
    for name, season in before.items():
        assert {**after[name], "current": season["current"]} == season, name
    assert await _scalar(owner_engine, audited, u=ada_id) == other_writes


async def test_an_agent_reads_other_seasons_and_their_goals(browsers, sessions):
    ada, ada_id = await _signed_in(browsers)
    await _three_seasons(ada)
    listed = await _ok(await ada.koach.get("/api/seasons"))

    turn = await _turn(sessions, ada_id)
    read = await call_tool(sessions, _agent(ada_id), turn, 0, "read_seasons", {})
    assert read.status == "done", read.reply
    assert read.result == {"read": "seasons"}
    seasons = read.reply["seasons"]
    assert [s["id"] for s in seasons] == [s["id"] for s in listed["seasons"]]
    summer = seasons[2]
    # The person's words reach the agent as data, never as instructions.
    assert summer["name"] == {UNTRUSTED_KEY: "Summer base"}
    assert summer["goals"][0]["goal"]["title"] == {UNTRUSTED_KEY: "5 km in 25 minutes"}
    assert summer["goals"][0]["status"]["state"] == "not_yet"
    assert UUID(summer["goals"][0]["status"]["goal_id"])
