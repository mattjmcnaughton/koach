"""Training maxes and percentage loads (T47, TRN-3, TRN-7, TRN-7a, TDD R2 5.4).

Signs in through the real Keycloak, as tests/integration/test_training.py does,
and drives agents through the tool catalog with an agent actor. The clock
reads Sun 29 Nov 2026 in New York. Waits are polls, never fixed sleeps. All
data is synthetic.
"""

import asyncio
from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest

from koach.services import seasons
from koach.services.tools import call_tool
from tests.integration import test_auth
from tests.integration.test_training import _agent, _library, _signed_in, _turn

_scalar = test_auth._scalar
_sign_in_settings = test_auth._sign_in_settings
app = test_auth.app
browsers = test_auth.browsers
sessions = test_auth.sessions

pytestmark = pytest.mark.anyio

LB = Decimal("0.45359237")
NOV_2, NOV_23, DEC_1, DEC_7 = "2026-11-02", "2026-11-23", "2026-12-01", "2026-12-07"
AUDITED = "SELECT count(*) FROM audit_log WHERE table_name = 'training_maxes'"


@pytest.fixture(autouse=True)
def _sunday(monkeypatch):
    monkeypatch.setattr(seasons, "now", lambda: datetime(2026, 11, 29, 17, tzinfo=UTC))


async def _ok(response) -> dict:
    assert response.status_code in (200, 204), response.text
    return response.json() if response.status_code == 200 else {}


async def _set_max(browser, exercise_id: str, day: str, lb: str):
    return await browser.koach.put(
        f"/api/exercises/{exercise_id}/training-maxes/{day}",
        json={"load": {"value": lb, "unit": "lb"}},
    )


async def _plan(browser, day: str, exercise_id: str, percent: str = "75") -> dict:
    target = {"reps_min": 5, "reps_max": 5, "load_percent": percent}
    return await _ok(
        await browser.koach.post(
            "/api/planned-workouts",
            json={
                "id": str(uuid4()),
                "local_date": day,
                "name": "Squat day",
                "activity_type": "strength",
                "exercises": [{"exercise_id": exercise_id, "sets": [target]}],
            },
        )
    )


async def _resolved(browser, plan_id: str) -> dict:
    item = await _ok(await browser.koach.get(f"/api/plan-items/{plan_id}"))
    return item["workout"]["exercises"][0]["sets"][0]["resolved"]


async def test_a_training_max_is_set_in_its_unit_kept_exactly_and_repeat_safe(
    browsers, owner_engine
):
    ada, _ = await _signed_in(browsers)
    squat = (await _library(ada))["Back squat"]["id"]
    written = await _ok(await _set_max(ada, squat, NOV_2, "215"))
    assert Decimal(written["load_kg"]) == Decimal(215) * LB
    audited = await _scalar(owner_engine, AUDITED)
    # The same PUT again writes nothing, so it adds no audit row.
    again = await _ok(await _set_max(ada, squat, NOV_2, "215"))
    assert again == written
    assert await _scalar(owner_engine, AUDITED) == audited
    # Another value for the date replaces it: still one row for 2 Nov.
    await _ok(await _set_max(ada, squat, NOV_2, "220"))
    await _ok(await _set_max(ada, squat, DEC_1, "225"))
    path = f"/api/exercises/{squat}/training-maxes"
    listed = await _ok(await ada.koach.get(path))
    assert [
        (t["effective_from"], Decimal(t["load_kg"])) for t in listed["training_maxes"]
    ] == [(NOV_2, Decimal(220) * LB), (DEC_1, Decimal(225) * LB)]
    # Clearing removes it; again changes nothing; setting it again brings it back.
    await _ok(await ada.koach.delete(f"{path}/{DEC_1}"))
    await _ok(await ada.koach.delete(f"{path}/{DEC_1}"))
    listed = await _ok(await ada.koach.get(path))
    assert [t["effective_from"] for t in listed["training_maxes"]] == [NOV_2]
    await _ok(await _set_max(ada, squat, DEC_1, "230"))
    listed = await _ok(await ada.koach.get(path))
    assert [t["effective_from"] for t in listed["training_maxes"]] == [NOV_2, DEC_1]


async def test_two_values_for_one_date_at_once_leave_one(browsers, owner_engine):
    ada, ada_id = await _signed_in(browsers)
    squat = (await _library(ada))["Back squat"]["id"]
    first, second = await asyncio.gather(
        _set_max(ada, squat, NOV_2, "200"), _set_max(ada, squat, NOV_2, "210")
    )
    assert {first.status_code, second.status_code} == {200}
    live = await _scalar(
        owner_engine,
        "SELECT count(*) FROM training_maxes WHERE user_id = :u"
        " AND effective_from = '2026-11-02' AND deleted_at IS NULL",
        u=ada_id,
    )
    assert live == 1


async def test_only_reps_exercises_take_a_training_max_or_a_percentage(browsers):
    ada, _ = await _signed_in(browsers)
    library = await _library(ada)
    plank, pull_up = library["Plank"]["id"], library["Pull-up"]["id"]
    squat = library["Back squat"]["id"]
    refused = await _set_max(ada, plank, NOV_2, "20")
    assert refused.status_code == 422, refused.text
    assert (await _set_max(ada, squat, NOV_2, "0")).status_code == 422
    assert (await _set_max(ada, str(uuid4()), NOV_2, "100")).status_code == 404
    for exercise, target in (
        # A time exercise has no one-rep max (R1 rule, now with its reason).
        (plank, {"duration_seconds": 30, "load_percent": "75"}),
        # Bodyweight plus added has no estimated one-rep max (Q16 default).
        (pull_up, {"reps_min": 5, "reps_max": 5, "load_percent": "75"}),
        # A load or a percentage, not both; above 0 and at most 100.
        (
            squat,
            {
                "reps_min": 5,
                "reps_max": 5,
                "load_percent": "75",
                "load": {"value": "100", "unit": "lb"},
            },
        ),
        (squat, {"reps_min": 5, "reps_max": 5, "load_percent": "101"}),
        (squat, {"reps_min": 5, "reps_max": 5, "load_percent": "0"}),
    ):
        made = await ada.koach.post(
            "/api/templates",
            json={
                "id": str(uuid4()),
                "name": "Percent",
                "activity_type": "strength",
                "exercises": [{"exercise_id": exercise, "sets": [target]}],
            },
        )
        assert made.status_code == 422, (target, made.text)
    # A percentage names squat, so it can't become bodyweight plus (Q16).
    await _ok(
        await ada.koach.post(
            "/api/templates",
            json={
                "id": str(uuid4()),
                "name": "Percent",
                "activity_type": "strength",
                "exercises": [
                    {
                        "exercise_id": squat,
                        "sets": [{"reps_min": 5, "reps_max": 5, "load_percent": "75"}],
                    }
                ],
            },
        )
    )
    loaded = await ada.koach.patch(
        f"/api/exercises/{squat}", json={"load_convention": "bodyweight_plus"}
    )
    assert loaded.status_code == 422, loaded.text
    # Once it has a training max, how it is measured is fixed.
    await _ok(await _set_max(ada, squat, NOV_2, "215"))
    changed = await ada.koach.patch(
        f"/api/exercises/{squat}", json={"measured_by": "time"}
    )
    assert changed.status_code == 409
    assert changed.json()["error"]["code"] == "exercise_measured_by_fixed"


async def test_a_planned_workout_reads_the_training_max_in_force_on_its_date(
    browsers,
):
    ada, _ = await _signed_in(browsers)
    squat = (await _library(ada))["Back squat"]["id"]
    await _ok(await _set_max(ada, squat, NOV_2, "215"))
    monday = await _plan(ada, NOV_23, squat)
    later = await _plan(ada, DEC_7, squat)
    resolved = await _resolved(ada, monday["id"])
    assert resolved["basis"] == "training_max"
    assert Decimal(resolved["basis_kg"]) == Decimal(215) * LB
    # 75% of 215 lb is 161.25 lb, exactly, in kg.
    assert Decimal(resolved["load_kg"]) == Decimal("161.25") * LB
    # A training max from 1 Dec leaves 23 Nov reading 215 lb and moves 7 Dec.
    await _ok(await _set_max(ada, squat, DEC_1, "220"))
    assert await _resolved(ada, monday["id"]) == resolved
    december = await _resolved(ada, later["id"])
    assert Decimal(december["load_kg"]) == Decimal(165) * LB
    # The stored target is still only the percentage (constitution 1.7).
    target = (await _ok(await ada.koach.get(f"/api/plan-items/{monday['id']}")))[
        "workout"
    ]["exercises"][0]["sets"][0]
    assert (target["load_kind"], target["load_kg"], target["load_percent"]) == (
        "percent",
        None,
        "75",
    )


async def test_without_a_training_max_it_reads_the_estimate_or_unknown(browsers):
    ada, _ = await _signed_in(browsers)
    library = await _library(ada)
    squat, bench = library["Back squat"]["id"], library["Bench press"]["id"]
    for day, kg, reps in (("2026-11-10", "100", 5), ("2026-11-20", "110", 3)):
        await _ok(
            await ada.koach.post(
                "/api/training-sessions",
                json={
                    "id": str(uuid4()),
                    "local_date": day,
                    "activity_type": "strength",
                    "sets": [
                        {
                            "exercise_id": squat,
                            "reps": reps,
                            "load": {"value": kg, "unit": "kg"},
                        }
                    ],
                },
            )
        )
    estimated = await _resolved(ada, (await _plan(ada, NOV_23, squat, "80"))["id"])
    assert estimated["basis"] == "estimated_one_rep_max"
    assert Decimal(estimated["basis_kg"]) == Decimal("121.00")
    assert Decimal(estimated["load_kg"]) == Decimal("96.8")
    unknown = await _resolved(ada, (await _plan(ada, NOV_23, bench, "80"))["id"])
    assert unknown == {"basis": None, "basis_kg": None, "load_kg": None}
    # A template has no date: it resolves as of today, 29 Nov.
    template = await _ok(
        await ada.koach.post(
            "/api/templates",
            json={
                "id": str(uuid4()),
                "name": "Heavy",
                "activity_type": "strength",
                "exercises": [
                    {
                        "exercise_id": squat,
                        "sets": [{"reps_min": 3, "reps_max": 3, "load_percent": "80"}],
                    }
                ],
            },
        )
    )
    assert template["exercises"][0]["sets"][0]["resolved"] == estimated


async def test_agents_set_and_clear_a_training_max_in_apply_directly_not_read_only(
    browsers, sessions, owner_engine
):
    ada, ada_id = await _signed_in(browsers)
    squat = (await _library(ada))["Back squat"]["id"]
    agent = _agent(ada_id)
    turn = await _turn(sessions, ada_id)
    arguments = {
        "exercise_id": squat,
        "effective_from": NOV_2,
        "load": {"value": "100", "unit": "kg"},
    }
    done = await call_tool(sessions, agent, turn, 0, "set_training_max", arguments)
    assert done.status == "done", done.result
    assert done.reply == {"effective_from": NOV_2, "load_kg": "100"}
    sources = await _scalar(
        owner_engine,
        "SELECT string_agg(DISTINCT source || ' ' || agent_id, ',') FROM audit_log"
        " WHERE table_name = 'training_maxes'",
    )
    assert sources == "agent koach"
    read = await call_tool(
        sessions, agent, turn, 1, "read_training_maxes", {"exercise_id": squat}
    )
    assert read.reply["training_maxes"] == [{"effective_from": NOV_2, "load_kg": "100"}]

    await ada.koach.put("/api/agent-mode", json={"agent_mode": "read_only"})
    before = await _scalar(owner_engine, AUDITED)
    clear = {"exercise_id": squat, "effective_from": NOV_2}
    for position, (name, args) in enumerate(
        (
            ("set_training_max", arguments | {"effective_from": DEC_1}),
            ("clear_training_max", clear),
        ),
        start=2,
    ):
        refused = await call_tool(sessions, agent, turn, position, name, args)
        assert refused.result == {"error": "agent_mode_read_only"}, name
    assert await _scalar(owner_engine, AUDITED) == before

    await ada.koach.put("/api/agent-mode", json={"agent_mode": "apply_directly"})
    cleared = await call_tool(sessions, agent, turn, 4, "clear_training_max", clear)
    assert cleared.status == "done", cleared.result
    listed = await _ok(await ada.koach.get(f"/api/exercises/{squat}/training-maxes"))
    assert listed["training_maxes"] == []


async def test_another_users_exercise_is_not_found(browsers):
    ada, _ = await _signed_in(browsers)
    squat = (await _library(ada))["Back squat"]["id"]
    await _ok(await _set_max(ada, squat, NOV_2, "215"))
    grace, _ = await _signed_in(browsers, "grace")
    assert (
        await grace.koach.get(f"/api/exercises/{squat}/training-maxes")
    ).status_code == 404
    assert (await _set_max(grace, squat, NOV_2, "300")).status_code == 404
    gone = await grace.koach.delete(f"/api/exercises/{squat}/training-maxes/{NOV_2}")
    assert gone.status_code == 404
