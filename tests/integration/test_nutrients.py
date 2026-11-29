"""Fibre, sugar, saturated fat and sodium (T45, FOOD-2, TDD R2 5.3, D5, D10).

Signs in through the real Keycloak and records as the person does; Koach runs
on the scripted stub model, and its meal photo goes through the real Turn
route. The clock reads 12:00 in New York on Wed 25 Nov 2026. All data is
synthetic.
"""

from decimal import Decimal
from uuid import uuid4

import pytest
from pydantic_ai.messages import ToolCallPart

from koach.services.tools import call_tool
from tests.integration import test_agent_recording, test_auth
from tests.integration.test_progress import _progress, _system, _target
from tests.integration.test_seasons import (
    WEDNESDAY,
    _agent,
    _habit,
    _ok,
    _signed_in,
    _wednesday,  # noqa: F401  (the clock, autouse)
)
from tests.integration.test_training import _turn
from tests.unit.test_photos import gps_photo

_scalar = test_auth._scalar
_sign_in_settings = test_auth._sign_in_settings
app = test_auth.app
browsers = test_auth.browsers
sessions = test_auth.sessions
koach_on = test_agent_recording.koach_on
_no_reply_left_running = test_agent_recording._no_reply_left_running
_send = test_agent_recording._send

pytestmark = pytest.mark.anyio

TODAY = WEDNESDAY.isoformat()
NEW = ["fibre_g", "sugar_g", "saturated_fat_g", "sodium_mg"]


async def _meal(browser, **values) -> dict:
    body = {"id": str(uuid4()), "local_date": TODAY, **values}
    return await _ok(await browser.koach.post("/api/meals", json=body))


async def test_a_fibre_habit_with_a_portion_without_fibre_is_incomplete(browsers):
    ada, _ = await _signed_in(browsers)
    system = await _system(ada)
    fibre = await _habit(
        ada, system, title="Fibre", matcher="nutrient", measurement_kind=None,
        nutrient="fibre_g", target=_target("30", "at_least"),
    )  # fmt: skip
    sodium = await _habit(
        ada, system, title="Sodium", matcher="nutrient", measurement_kind=None,
        nutrient="sodium_mg", target=_target("2300", "at_most"),
    )  # fmt: skip
    recorded = await _meal(
        ada,
        portions=[
            {"food": "Lentils", "fibre_g": "8", "sodium_mg": "450"},
            {"food": "Rice", "sodium_mg": "5.5"},
        ],
    )
    totals = recorded["meal"]["totals"]
    assert (totals["fibre_g"], totals["sodium_mg"]) == ("8", "455.5")
    assert totals["incomplete"] == ["fibre_g"]
    # A meal of totals only counts its own; sodium sums in mg, never in grams.
    await _meal(ada, totals={"sodium_mg": "1200", "sugar_g": "14"})

    found = await _progress(ada)

    def reads(habit):
        p = found[habit["id"]]["progress"]
        return p["state"], p["value"], p["incomplete"], p["gaps"]

    # 8 g known and a portion without fibre: "8+ g", not judged short of 30.
    assert reads(fibre) == ("in_progress", "8", True, {"meal": 1, "portion": 1})
    assert reads(sodium) == ("on_target", "1655.5", False, {})


async def test_each_new_nutrient_is_zero_or_more_and_named_by_unit(browsers):
    ada, _ = await _signed_in(browsers)
    for name in NEW:
        negative = await ada.koach.post(
            "/api/meals",
            json={"id": str(uuid4()), "local_date": TODAY, "totals": {name: "-1"}},
        )
        assert negative.status_code == 422, name
    # A unitless name is not one of them.
    unitless = await ada.koach.post(
        "/api/meals",
        json={"id": str(uuid4()), "local_date": TODAY, "totals": {"fibre": "3"}},
    )
    assert unitless.status_code == 422


async def test_a_photo_estimate_marks_the_four_and_the_marks_follow_d10(
    browsers, koach_on
):
    ada, _ = await _signed_in(browsers)
    estimate = {
        "food": "Granola bar",
        "amount": "1 bar",
        "calories": "190",
        "fibre_g": "3",
        "sugar_g": "12",
        "saturated_fat_g": "1.5",
        "sodium_mg": "95",
        "estimated": ["amount", "calories", *NEW],
    }
    koach_on(
        ToolCallPart("record_meal", {"local_date": TODAY, "portions": [estimate]}),
        "From your photo: a granola bar, all estimated. The photo isn't kept.",
    )
    await _send(ada, "snack", gps_photo(320, 240))
    found = await _ok(await ada.koach.get(f"/api/entries?from={TODAY}&to={TODAY}"))
    [meal] = [e for e in found["entries"] if e["kind"] == "meal"]
    [portion] = meal["meal"]["portions"]
    assert [portion[n] for n in NEW] == ["3", "12", "1.5", "95"]
    assert sorted(portion["estimated"]) == sorted(["amount", "calories", *NEW])
    assert set(NEW) <= set(meal["meal"]["totals"]["estimated"])

    # The person's fibre clears only fibre's mark.
    edited = await _ok(
        await ada.koach.patch(
            f"/api/meals/{meal['id']}",
            json={"portions": [{"id": portion["id"], "fibre_g": "4"}]},
        )
    )
    [portion] = edited["meal"]["portions"]
    assert Decimal(portion["fibre_g"]) == 4
    assert sorted(portion["estimated"]) == sorted(
        ["amount", "calories", "sugar_g", "saturated_fat_g", "sodium_mg"]
    )

    # A usual meal saved from it copies the marks, and so does a meal from that.
    usual = await _ok(
        await ada.koach.post(
            "/api/usual-meals",
            json={"id": str(uuid4()), "name": "Bar", "from_meal_id": meal["id"]},
        )
    )
    copied = await _meal(ada, usual_meal_id=usual["id"])
    [again] = copied["meal"]["portions"]
    assert [again[n] for n in NEW] == ["4", "12", "1.5", "95"]
    assert sorted(again["estimated"]) == sorted(portion["estimated"])


async def test_an_agents_totals_only_meal_marks_the_new_nutrients(browsers, sessions):
    ada, ada_id = await _signed_in(browsers)
    done = await call_tool(
        sessions,
        _agent(ada_id),
        await _turn(sessions, ada_id),
        0,
        "record_meal",
        {
            "local_date": TODAY,
            "description": "Ramen out",
            "totals": {"calories": "650", "sodium_mg": "2100", "fibre_g": "4"},
            "totals_estimated": ["calories", "sodium_mg"],
        },
    )
    assert done.status == "done", done.reply
    totals = done.reply["entry"]["meal"]["totals"]
    assert (totals["sodium_mg"], totals["fibre_g"]) == ("2100", "4")
    assert totals["estimated"] == ["calories", "sodium_mg"]
