"""Goal values and goal status from real data (T18, TDD 5.2, 7.2, SEA-2c to SEA-2g).

Signs in through the real Keycloak and records as the person does, and drives
agents through the tool catalog with an agent actor. The clock reads 12:00 in
New York on Wed 25 Nov 2026; goals start Mon 2 Nov. Weeks: 2-8, 9-15, 16-22
and 23-29 Nov.

Deleting what reached a goal returns it to not yet for each reading: a goal
value, a weigh-in and, from T13, a recorded set.
"""

import asyncio
from datetime import date
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from koach.services import goals, seasons
from koach.services.tools import call_tool
from koach.services.tools.goals import GOAL_TOOLS
from koach.services.unit_of_work import unit_of_work
from tests.integration import test_auth
from tests.integration.conftest import suggestions_settled
from tests.integration.test_progress import _statements
from tests.integration.test_seasons import (
    MONDAY,
    STARTED,
    TUESDAY,
    WEDNESDAY,
    _agent,
    _goal,
    _ok,
    _on,
    _person,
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

FIVE_K = {
    "title": "5 km in 25 minutes",
    "kind": "reach",
    "reads": "goal_values",
    "unit": "min",
    "direction": "at_most",
    "threshold": "25",
    "threshold_high": None,
    "load_unit": None,
}
WAIST = {
    "title": "Waist at most 86 cm",
    "kind": "keep",
    "reads": "goal_values",
    "unit": "cm",
    "direction": "at_most",
    "threshold": "86",
    "threshold_high": None,
    "load_unit": None,
}


async def _add_goal(browser, season_id: str, **overrides) -> dict:
    body = _goal(season_id, **overrides)
    return (await _ok(await browser.koach.post("/api/goals", json=body)))["goal"]


async def _value(browser, goal_id: str, day, value: str, **extra):
    body = {
        "id": str(uuid4()),
        "goal_id": goal_id,
        "on_date": day.isoformat(),
        "value": value,
        **extra,
    }
    return await browser.koach.post("/api/goal-values", json=body)


async def _weigh_in(browser, day, kg: str, at: str | None = None) -> str:
    body = {
        "id": str(uuid4()),
        "kind": "body_weight",
        "local_date": day.isoformat(),
        "local_time": at,
        "value": {"value": kg, "unit": "kg"},
    }
    await _ok(await browser.koach.post("/api/measurements", json=body))
    return body["id"]


async def _status(browser) -> dict:
    found = await _ok(await browser.koach.get("/api/goal-status"))
    return {g["goal_id"]: g for g in found["goals"]}


async def _values(browser, goal_id: str) -> list[dict]:
    found = await _ok(await browser.koach.get(f"/api/goals/{goal_id}/values"))
    return found["values"]


def _reads(status: dict) -> tuple:
    value = status["value"]
    return (
        status["state"],
        None if value is None else (value["on_date"], value["value"]),
        status["estimated"],
    )


async def test_a_value_is_refused_where_the_goal_takes_none(browsers):
    ada, _ = await _signed_in(browsers)
    season = await _season(ada)
    five_k = await _add_goal(ada, season["id"], **FIVE_K)
    weight = await _add_goal(ada, season["id"])

    def refused(response, code: str, status: int, field: str | None = None):
        assert response.status_code == status, response.text
        error = response.json()["error"]
        assert error["code"] == code
        if field:
            assert [d["field"] for d in error["details"]] == [field]

    # A goal that reads body weight takes its number from the log.
    refused(
        await _value(ada, weight["id"], MONDAY, "76"),
        "goal_reads_something_else",
        409,
    )
    refused(
        await _value(ada, five_k["id"], STARTED.replace(day=1), "26"),
        "validation_failed",
        422,
        "on_date",
    )
    refused(
        await _value(ada, five_k["id"], WEDNESDAY.replace(day=26), "26"),
        "validation_failed",
        422,
        "on_date",
    )
    # The goal's first day and today are both allowed.
    await _ok(await _value(ada, five_k["id"], STARTED, "27"))
    await _ok(await _value(ada, five_k["id"], WEDNESDAY, "26"))

    await _ok(await ada.koach.delete(f"/api/goals/{five_k['id']}"))
    refused(await _value(ada, five_k["id"], TUESDAY, "25.5"), "ended", 409)
    # Its values stay, and its status stops the day before it was removed.
    assert len(await _values(ada, five_k["id"])) == 2
    status = (await _status(ada))[five_k["id"]]
    assert (status["as_of"], _reads(status)) == (
        TUESDAY.isoformat(),
        ("not_yet", (STARTED.isoformat(), "27"), False),
    )


async def test_a_second_value_on_a_date_replaces_the_first(browsers, owner_engine):
    ada, ada_id = await _signed_in(browsers)
    season = await _season(ada)
    five_k = await _add_goal(ada, season["id"], **FIVE_K)
    first = await _value(ada, five_k["id"], MONDAY, "26.5")
    first_id = (await _ok(first))["id"]

    # Repeating the same ID returns the original and writes nothing.
    audited = (
        "SELECT count(*) FROM audit_log WHERE user_id = :u"
        " AND table_name = 'goal_values'"
    )
    before = await _scalar(owner_engine, audited, u=ada_id)
    body = {
        "id": first_id,
        "goal_id": five_k["id"],
        "on_date": MONDAY.isoformat(),
        "value": "26.5",
    }
    again = await _ok(await ada.koach.post("/api/goal-values", json=body))
    assert again == await _ok(first)
    assert await _scalar(owner_engine, audited, u=ada_id) == before
    conflict = await ada.koach.post("/api/goal-values", json={**body, "value": "24"})
    assert conflict.status_code == 409, conflict.text

    second = await _ok(await _value(ada, five_k["id"], MONDAY, "25.9"))
    assert [(v["id"], v["value"]) for v in await _values(ada, five_k["id"])] == [
        (second["id"], "25.9")
    ]
    # The audit log keeps the replaced value.
    replaced = await _scalar(
        owner_engine,
        "SELECT before->>'value' FROM audit_log WHERE table_name = 'goal_values'"
        " AND operation = 'UPDATE' AND (after->>'id')::uuid = :id"
        " AND after->>'deleted_at' IS NOT NULL",
        id=UUID(first_id),
    )
    assert replaced == "26.5"


async def test_two_values_for_one_date_at_once_leave_one(browsers, owner_engine):
    ada, ada_id = await _signed_in(browsers)
    season = await _season(ada)
    five_k = await _add_goal(ada, season["id"], **FIVE_K)
    answers = await asyncio.gather(
        *(_value(ada, five_k["id"], MONDAY, str(26 + n)) for n in range(4))
    )
    assert [a.status_code for a in answers] == [200] * 4
    live = await _scalar(
        owner_engine,
        "SELECT count(*) FROM goal_values WHERE user_id = :u AND deleted_at IS NULL",
        u=ada_id,
    )
    assert live == 1


async def test_editing_a_value_keeps_its_rules(browsers):
    ada, _ = await _signed_in(browsers)
    season = await _season(ada)
    five_k = await _add_goal(ada, season["id"], **FIVE_K)
    monday = await _ok(await _value(ada, five_k["id"], MONDAY, "26"))
    await _ok(await _value(ada, five_k["id"], TUESDAY, "25.5"))
    path = f"/api/goal-values/{monday['id']}"

    edited = await _ok(await ada.koach.patch(path, json={"value": "25.2"}))
    assert (edited["on_date"], edited["value"]) == (MONDAY.isoformat(), "25.2")
    # Onto a date that has a value: a conflict, as for a day total.
    moved = await ada.koach.patch(path, json={"on_date": TUESDAY.isoformat()})
    assert moved.status_code == 409, moved.text
    late = await ada.koach.patch(path, json={"on_date": "2026-11-26"})
    assert late.json()["error"]["code"] == "validation_failed"
    early = await ada.koach.patch(path, json={"on_date": "2026-11-01"})
    assert early.json()["error"]["code"] == "validation_failed"
    assert [v["value"] for v in await _values(ada, five_k["id"])] == ["25.5", "25.2"]
    await _ok(await ada.koach.delete(f"/api/goals/{five_k['id']}"))
    ended = await ada.koach.patch(path, json={"value": "25"})
    assert ended.json()["error"]["code"] == "ended"


async def test_a_repeat_returns_the_original_even_at_once_or_after_removal(browsers):
    ada, _ = await _signed_in(browsers)
    season = await _season(ada)
    five_k = await _add_goal(ada, season["id"], **FIVE_K)
    body = {
        "id": str(uuid4()),
        "goal_id": five_k["id"],
        "on_date": MONDAY.isoformat(),
        "value": "26",
    }
    answers = await asyncio.gather(
        *(ada.koach.post("/api/goal-values", json=body) for _ in range(4))
    )
    assert [a.status_code for a in answers] == [200] * 4, [a.text for a in answers]
    assert len({a.json()["id"] for a in answers}) == 1
    await _ok(await ada.koach.delete(f"/api/goals/{five_k['id']}"))
    again = await _ok(await ada.koach.post("/api/goal-values", json=body))
    assert again == answers[0].json()


async def test_deleting_the_value_that_reached_a_goal_returns_it_to_not_yet(
    browsers,
):
    ada, _ = await _signed_in(browsers)
    season = await _season(ada)
    five_k = await _add_goal(ada, season["id"], **FIVE_K)
    for day, value in ((8, "26.5"), (15, "25.4"), (22, "24.8")):
        await _ok(await _value(ada, five_k["id"], MONDAY.replace(day=day), value))
    reached = (await _status(ada))[five_k["id"]]
    assert _reads(reached) == ("reached", ("2026-11-22", "24.8"), False)

    (latest, *_) = await _values(ada, five_k["id"])
    await _ok(await ada.koach.delete(f"/api/goal-values/{latest['id']}"), 204)
    # Deleting again changes nothing.
    await _ok(await ada.koach.delete(f"/api/goal-values/{latest['id']}"), 204)
    status = (await _status(ada))[five_k["id"]]
    assert _reads(status) == ("not_yet", ("2026-11-15", "25.4"), False)


async def test_deleting_the_weigh_in_that_reached_a_goal_returns_it_to_not_yet(
    browsers,
):
    ada, _ = await _signed_in(browsers)
    season = await _season(ada)
    goal = await _add_goal(
        ada, season["id"], title="Down to 80 kg", kind="reach",
        direction="at_most", threshold="80", threshold_high=None,
    )  # fmt: skip
    await _weigh_in(ada, MONDAY, "81.2")
    reaching = await _weigh_in(ada, TUESDAY, "79.8")
    assert (await _status(ada))[goal["id"]]["state"] == "reached"
    await _ok(await ada.koach.delete(f"/api/entries/{reaching}"), 204)
    status = (await _status(ada))[goal["id"]]
    assert _reads(status) == ("not_yet", (MONDAY.isoformat(), "81.2"), False)


async def _deadlift(browser) -> str:
    found = await _ok(await browser.koach.get("/api/exercises"))
    return next(e["id"] for e in found["exercises"] if e["name"] == "Deadlift")


def _record_goal(exercise_id: str, **overrides) -> dict:
    return {
        "title": "Deadlift 140 kg for 1",
        "kind": "reach",
        "reads": "personal_record",
        "direction": "at_least",
        "threshold": "140",
        "threshold_high": None,
        "load_unit": "kg",
        "exercise_id": exercise_id,
        "reps": 1,
        **overrides,
    }


async def _session(browser, day, sets: list[dict]) -> str:
    body = {
        "id": str(uuid4()),
        "local_date": day.isoformat(),
        "activity_type": "strength",
        "sets": sets,
    }
    await _ok(await browser.koach.post("/api/training-sessions", json=body))
    return body["id"]


def _lift(exercise_id: str, kg: str, reps: int, **extra) -> dict:
    return {
        "exercise_id": exercise_id,
        "reps": reps,
        "load": {"value": kg, "unit": "kg"},
        **extra,
    }


async def test_deleting_the_set_that_reached_a_goal_returns_it_to_not_yet(
    browsers,
):
    """The first proof case of T18, with sets from T13."""
    ada, _ = await _signed_in(browsers)
    season = await _season(ada)
    deadlift = await _deadlift(ada)
    goal = await _add_goal(ada, season["id"], **_record_goal(deadlift))
    # Monday's best working single is 135 kg; a heavier warm-up never counts.
    await _session(
        ada,
        MONDAY,
        [
            _lift(deadlift, "150", 1, set_type="warm_up"),
            _lift(deadlift, "135", 1),
            {"exercise_id": deadlift, "reps": 1},  # load unknown
        ],
    )
    tuesday = await _session(
        ada, TUESDAY, [_lift(deadlift, "100", 5), _lift(deadlift, "142.5", 1)]
    )
    reached = (await _status(ada))[goal["id"]]
    assert _reads(reached) == ("reached", (TUESDAY.isoformat(), "142.5"), False)

    # Delete the reaching set: the session's sets are sent without it.
    edited = await ada.koach.patch(
        f"/api/training-sessions/{tuesday}", json={"sets": [_lift(deadlift, "100", 5)]}
    )
    await _ok(edited)
    status = (await _status(ada))[goal["id"]]
    # Not yet, with the best so far: Monday's 135 kg, above Tuesday's 100 × 5.
    assert _reads(status) == ("not_yet", (MONDAY.isoformat(), "135"), False)
    # Recording it again reaches it again, and deleting the session undoes that.
    await ada.koach.patch(
        f"/api/training-sessions/{tuesday}", json={"sets": [_lift(deadlift, "141", 1)]}
    )
    assert (await _status(ada))[goal["id"]]["state"] == "reached"
    await _ok(await ada.koach.delete(f"/api/entries/{tuesday}"), 204)
    status = (await _status(ada))[goal["id"]]
    assert _reads(status) == ("not_yet", (MONDAY.isoformat(), "135"), False)


async def test_a_personal_record_needs_the_goals_reps_and_its_own_exercise(browsers):
    ada, _ = await _signed_in(browsers)
    season = await _season(ada)
    deadlift = await _deadlift(ada)
    goal = await _add_goal(
        ada, season["id"], **_record_goal(deadlift, title="140 kg for 3", reps=3)
    )
    found = await _ok(await ada.koach.get("/api/exercises"))
    squat = next(e["id"] for e in found["exercises"] if e["name"] == "Back squat")
    # A heavy single, and a heavy squat triple: neither is a deadlift triple.
    await _session(ada, MONDAY, [_lift(deadlift, "150", 1), _lift(squat, "160", 3)])
    assert _reads((await _status(ada))[goal["id"]]) == ("not_yet", None, False)
    await _session(ada, TUESDAY, [_lift(deadlift, "140", 3)])
    status = (await _status(ada))[goal["id"]]
    assert _reads(status) == ("reached", (TUESDAY.isoformat(), "140"), False)


async def test_body_weight_status_reads_the_days_latest_weigh_in(browsers, sessions):
    ada, ada_id = await _signed_in(browsers)
    season = await _season(ada)
    goal = await _add_goal(ada, season["id"])
    waist = await _add_goal(ada, season["id"], **WAIST)
    await _weigh_in(ada, MONDAY.replace(day=17), "78.6")
    await _weigh_in(ada, MONDAY.replace(day=21), "77.5")
    await _weigh_in(ada, TUESDAY, "78.3", "21:00")
    await _weigh_in(ada, TUESDAY, "77.9", "07:00")
    # Another User's weigh-ins are never read.
    grace, _ = await _signed_in(browsers, "grace")
    await _weigh_in(grace, WEDNESDAY, "76")

    found = await _status(ada)
    status = found[goal["id"]]
    assert _reads(status) == ("slipped", (TUESDAY.isoformat(), "78.3"), False)
    assert [(w["first"], w["state"]) for w in status["weeks"]] == [
        ("2026-11-02", "not_recorded"),
        ("2026-11-09", "not_recorded"),
        ("2026-11-16", "held"),
        ("2026-11-23", "slipped"),
    ]
    assert (status["weeks_recorded"], status["weeks_total"]) == (2, 4)
    assert _reads(found[waist["id"]]) == ("not_known", None, False)

    # An agent's estimate today decides it, and the status says so.
    turn = await _turn(sessions, ada_id)
    estimate = await call_tool(
        sessions, _agent(ada_id), turn, 0, "record_entry",
        {"kind": "body_weight", "local_date": WEDNESDAY.isoformat(),
         "value": "77", "unit": "kg", "estimated": True},
    )  # fmt: skip
    assert estimate.status == "done", estimate.reply
    status = (await _status(ada))[goal["id"]]
    assert _reads(status) == ("holding", (WEDNESDAY.isoformat(), "77"), True)


async def test_a_keep_goal_after_its_window(browsers, monkeypatch):
    ada, _ = await _signed_in(browsers)
    season = await _season(ada)
    goal = await _add_goal(ada, season["id"], end_date="2026-11-29")
    for day, kg in ((5, "76.8"), (19, "78.4"), (24, "77.9")):
        await _weigh_in(ada, MONDAY.replace(day=day), kg)
    monkeypatch.setattr(seasons, "now", _on(MONDAY.replace(month=12, day=1)))
    status = (await _status(ada))[goal["id"]]
    assert (status["state"], status["weeks_recorded"], status["weeks_total"]) == (
        "not_kept",
        3,
        4,
    )


async def test_an_agent_records_edits_and_deletes_goal_values(
    browsers, sessions, owner_engine
):
    ada, ada_id = await _signed_in(browsers)
    season = await _season(ada)
    five_k = await _add_goal(ada, season["id"], **FIVE_K)
    persons = await _ok(await _value(ada, five_k["id"], MONDAY, "26"))
    agent = _agent(ada_id)
    turn = await _turn(sessions, ada_id)

    async def call(position: int, name: str, **arguments):
        found = await call_tool(sessions, agent, turn, position, name, arguments)
        assert found.status == "done", (name, found.reply)
        return found

    recorded = await call(
        0, "record_goal_value", goal_id=five_k["id"],
        on_date=TUESDAY.isoformat(), value="25.6",
    )  # fmt: skip
    value = recorded.reply["value"]
    assert (value["source"], value["agent_id"]) == ("agent", "koach")
    assert recorded.result == {
        "value_id": value["id"],
        "goal_id": five_k["id"],
        "on_date": TUESDAY.isoformat(),
    }
    # Running the same call again creates nothing new (TDD 5.7).
    again = await call_tool(
        sessions, agent, turn, 0, "record_goal_value",
        {"goal_id": five_k["id"], "on_date": TUESDAY.isoformat(), "value": "25.6"},
    )  # fmt: skip
    assert again.result == recorded.result

    # The agent edits the person's value; the credit stays the person's.
    edited = await call(1, "edit_goal_value", value_id=persons["id"], value="25.9")
    assert (edited.reply["value"]["value"], edited.reply["value"]["source"]) == (
        "25.9",
        "person",
    )
    who = await _scalar(
        owner_engine,
        "SELECT source || '/' || agent_id || '/' || interface FROM audit_log"
        " WHERE table_name = 'goal_values' AND operation = 'UPDATE'"
        " AND (after->>'id')::uuid = :id",
        id=UUID(persons["id"]),
    )
    assert who == "agent/koach/agent"
    await call(2, "delete_goal_value", value_id=persons["id"])
    listed = await call(3, "read_goal_values", goal_id=five_k["id"])
    assert [v["id"] for v in listed.reply["values"]] == [value["id"]]
    status = await call(4, "read_goal_status")
    (found,) = status.reply["status"]["goals"]
    assert (found["state"], found["value"]["value"]) == ("not_yet", "25.6")
    assert status.result == {"season_id": season["id"], "today": WEDNESDAY.isoformat()}


async def test_read_only_refuses_every_goal_value_write(
    browsers, sessions, owner_engine
):
    ada, ada_id = await _signed_in(browsers)
    season = await _season(ada)
    five_k = await _add_goal(ada, season["id"], **FIVE_K)
    persons = await _ok(await _value(ada, five_k["id"], MONDAY, "26"))
    # Arguments that would each succeed in Apply directly.
    writes = {
        "record_goal_value": {
            "goal_id": five_k["id"],
            "on_date": TUESDAY.isoformat(),
            "value": "25",
        },
        "edit_goal_value": {"value_id": persons["id"], "value": "25.5"},
        "delete_goal_value": {"value_id": persons["id"]},
    }
    assert set(writes) == {t.name for t in GOAL_TOOLS if t.writes}
    await _ok(await ada.koach.put("/api/agent-mode", json={"agent_mode": "read_only"}))
    audited = (
        "SELECT count(*) FROM audit_log WHERE user_id = :u"
        " AND table_name = 'goal_values'"
    )
    before = await _scalar(owner_engine, audited, u=ada_id)
    turn = await _turn(sessions, ada_id)
    for position, (name, arguments) in enumerate(writes.items()):
        refused = await call_tool(
            sessions, _agent(ada_id), turn, position, name, arguments
        )
        assert (refused.status, refused.reply) == (
            "failed",
            {"error": "agent_mode_read_only"},
        ), name
    assert await _scalar(owner_engine, audited, u=ada_id) == before
    reads = {"read_goal_status": {}, "read_goal_values": {"goal_id": five_k["id"]}}
    assert set(reads) == {t.name for t in GOAL_TOOLS if not t.writes}
    for position, (name, arguments) in enumerate(reads.items(), start=10):
        read = await call_tool(
            sessions, _agent(ada_id), turn, position, name, arguments
        )
        assert read.status == "done", (name, read.reply)


async def test_reading_goal_status_takes_the_same_queries_for_any_number_of_goals(
    browsers, sessions, app_engine
):
    """No N+1: each query is a round trip to Neon (the Accanto lesson)."""
    ada, ada_id = await _signed_in(browsers)
    season = await _season(ada)
    await _weigh_in(ada, MONDAY, "77")

    async def count() -> int:
        await suggestions_settled()
        with _statements(app_engine) as seen:
            await _status(ada)
        return len(seen)

    # One goal of each reading the status reads from the database.
    deadlift = await _deadlift(ada)
    await _session(ada, MONDAY, [_lift(deadlift, "120", 1)])
    await _add_goal(ada, season["id"])
    first = await _add_goal(ada, season["id"], **FIVE_K)
    await _ok(await _value(ada, first["id"], MONDAY, "26"))
    await _add_goal(ada, season["id"], **_record_goal(deadlift))
    few = await count()
    for n in range(6):
        more = await _add_goal(ada, season["id"], **{**WAIST, "title": f"Waist {n}"})
        await _ok(await _value(ada, more["id"], MONDAY, "85"))
        await _add_goal(ada, season["id"], title=f"Body weight {n}", end_date=None)
        await _add_goal(
            ada, season["id"], **_record_goal(deadlift, title=f"Deadlift {n}")
        )
    many = await count()
    assert many == few, (few, many)
    # The read itself: profile, season, goals, goal values, weigh-ins and sets.
    await suggestions_settled()
    with _statements(app_engine) as seen:
        view = await goals.read_goal_status(sessions, ada_id)
    assert len(view.goals) == 21
    assert len(seen) <= 6, seen


async def test_koach_app_cannot_delete_or_move_a_goal_value(browsers, sessions):
    ada, ada_id = await _signed_in(browsers)
    season = await _season(ada)
    five_k = await _add_goal(ada, season["id"], **FIVE_K)
    value = UUID((await _ok(await _value(ada, five_k["id"], MONDAY, "26")))["id"])
    other = await _add_goal(ada, season["id"], **WAIST)
    for sql, params in (
        ("DELETE FROM goal_values WHERE id = :v", {}),
        ("UPDATE goal_values SET source = 'agent' WHERE id = :v", {}),
        ("UPDATE goal_values SET goal_id = :g WHERE id = :v", {"g": other["id"]}),
    ):
        with pytest.raises(DBAPIError, match="permission denied"):
            async with unit_of_work(_person(ada_id), sessions) as session:
                await session.execute(text(sql), {"v": value, **params})


async def test_another_users_goal_values_are_not_found(browsers):
    ada, _ = await _signed_in(browsers)
    grace, _ = await _signed_in(browsers, "grace")
    season = await _season(ada)
    five_k = await _add_goal(ada, season["id"], **FIVE_K)
    value = await _ok(await _value(ada, five_k["id"], MONDAY, "26"))

    assert (
        await grace.koach.get(f"/api/goals/{five_k['id']}/values")
    ).status_code == 404
    recorded = await _value(grace, five_k["id"], MONDAY, "20")
    assert recorded.status_code == 404, recorded.text
    path = f"/api/goal-values/{value['id']}"
    assert (await grace.koach.patch(path, json={"value": "1"})).status_code == 404
    await _ok(await grace.koach.delete(path), 204)
    assert [v["value"] for v in await _values(ada, five_k["id"])] == ["26"]


async def test_delete_all_my_data_removes_goal_values(browsers, owner_engine):
    ada, ada_id = await _signed_in(browsers)
    grace, grace_id = await _signed_in(browsers, "grace")
    for browser in (ada, grace):
        season = await _season(browser)
        five_k = await _add_goal(browser, season["id"], **FIVE_K)
        await _ok(await _value(browser, five_k["id"], MONDAY, "26"))
    count = "SELECT count(*) FROM goal_values WHERE user_id = :u"
    assert await _scalar(owner_engine, count, u=ada_id) == 1
    await _ok(await ada.koach.post("/api/delete-all-my-data"))
    assert await _scalar(owner_engine, count, u=ada_id) == 0
    assert await _scalar(owner_engine, count, u=grace_id) == 1


# --- T71: counts from the day a goal was created, and best time ----------------

TEN_K = {
    "title": "10K under 50:00",
    "kind": "reach",
    "reads": "best_time",
    "direction": "at_most",
    "threshold": "3000",
    "threshold_high": None,
    "load_unit": None,
    "distance_m": "10000",
}


async def _run(browser, day, seconds: int | None, km: str | None) -> str:
    body = {
        "id": str(uuid4()),
        "local_date": day.isoformat(),
        "activity_type": "run",
        "duration_seconds": seconds,
        "distance": None if km is None else {"value": km, "unit": "km"},
    }
    await _ok(await browser.koach.post("/api/training-sessions", json=body))
    return body["id"]


async def test_a_10k_goal_reads_49_08_only_when_created_by_the_day_of_the_run(
    browsers, monkeypatch
):
    """T71's first proof: a 10,000 m run of 49:08 on 28 Nov reads 49:08
    (7:54/mi) for a 10K goal created on 28 Nov, and none for one created on
    29 Nov, which still shows 49:08 as its all-time best."""
    monkeypatch.setattr(seasons, "now", _on(date(2026, 12, 2)))
    ada, _ = await _signed_in(browsers)
    season = await _season(ada)
    on_28 = await _add_goal(ada, season["id"], **TEN_K, started_on="2026-11-28")
    on_29 = await _add_goal(ada, season["id"], **TEN_K, started_on="2026-11-29")
    assert on_29["counts_from"] == "2026-11-29"
    await _run(ada, date(2026, 11, 28), 49 * 60 + 8, "10")
    # Neither a run too short, nor one without a time, ever counts.
    await _run(ada, date(2026, 11, 30), 20 * 60, "5")
    await _run(ada, date(2026, 12, 1), None, "12")

    status = await _status(ada)
    read = status[on_28["id"]]
    # 2948 s over 10 km: 294.8 s/km, which is 474.4 s/mi, 7:54/mi.
    assert read["value"] == {
        "on_date": "2026-11-28",
        "value": "2948",
        "estimated": False,
        "pace_s_per_km": "294.8",
    }
    assert read["state"] == "reached"
    later = status[on_29["id"]]
    assert (later["state"], later["value"]) == ("not_yet", None)
    assert later["all_time_best"]["value"] == "2948"
    assert later["all_time_best"]["on_date"] == "2026-11-28"

    # A longer run counts at its pace over 10 km: 52:30 for 10.4 km is 50:29.
    await _run(ada, date(2026, 12, 2), 52 * 60 + 30, "10.4")
    later = (await _status(ada))[on_29["id"]]
    assert (later["state"], later["value"]["value"]) == ("not_yet", "3029")
    assert later["value"]["pace_s_per_km"] == "302.9"


async def test_a_squat_before_the_goal_was_created_never_reaches_it(
    browsers, monkeypatch
):
    """T71's second proof: a 245 × 5 squat on 12 Nov does not reach a goal
    created on 29 Nov, and its all-time best still shows 245 × 5."""
    monkeypatch.setattr(seasons, "now", _on(date(2026, 12, 2)))
    ada, _ = await _signed_in(browsers)
    season = await _season(ada)
    found = await _ok(await ada.koach.get("/api/exercises"))
    squat = next(e["id"] for e in found["exercises"] if e["name"] == "Back squat")
    goal = await _add_goal(
        ada,
        season["id"],
        **_record_goal(
            squat, title="Squat 245 × 5", threshold="245", load_unit="lb", reps=5
        ),
        started_on="2026-11-29",
    )
    load = {"value": "245", "unit": "lb"}
    await _session(
        ada, date(2026, 11, 12), [{"exercise_id": squat, "reps": 5, "load": load}]
    )
    await _session(ada, date(2026, 11, 30), [_lift(squat, "100", 5)])

    status = (await _status(ada))[goal["id"]]
    assert status["state"] == "not_yet"
    # Its best since 29 Nov is Monday's 100 kg, never the 12 Nov set.
    assert (status["value"]["on_date"], status["value"]["value"]) == (
        "2026-11-30",
        "100",
    )
    assert status["all_time_best"]["on_date"] == "2026-11-12"
    assert Decimal(status["all_time_best"]["value"]) == Decimal("245") * Decimal(
        "0.45359237"
    )


async def test_a_best_time_goal_states_its_distance_and_is_fixed(browsers):
    ada, _ = await _signed_in(browsers)
    season = await _season(ada)
    for overrides in (
        {"distance_m": None},
        {"kind": "keep"},
        {"direction": "at_least"},
        {"threshold": "0"},
        {"load_unit": "kg"},
    ):
        body = _goal(season["id"], **{**TEN_K, **overrides})
        refused = await ada.koach.post("/api/goals", json=body)
        assert refused.status_code == 422, (overrides, refused.text)
    # Only a best-time goal names a distance.
    body = _goal(season["id"], **{**FIVE_K, "distance_m": "5000"})
    assert (await ada.koach.post("/api/goals", json=body)).status_code == 422
    goal = await _add_goal(ada, season["id"], **TEN_K)
    changed = await ada.koach.patch(
        f"/api/goals/{goal['id']}", json={"distance_m": "5000"}
    )
    assert changed.status_code == 422  # not an editable field
