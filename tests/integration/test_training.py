"""Exercise library and training sessions (T13, D4, TDD 5.6, 7).

Signs in through the real Keycloak, as tests/integration/test_entries.py does,
and drives agents through the services with an agent actor, as the tool
catalog (T19) will. All data is synthetic.
"""

import asyncio
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from koach.domain.training import SetValues
from koach.repositories.training import ExerciseRepository
from koach.services.tools import CATALOG, call_tool
from koach.services.unit_of_work import Actor, unit_of_work
from tests.integration import test_auth
from tests.integration.conversations import koach_conversation

_scalar = test_auth._scalar
_sign_in_settings = test_auth._sign_in_settings
app = test_auth.app
browsers = test_auth.browsers
sessions = test_auth.sessions

pytestmark = pytest.mark.anyio

SUNDAY = "2026-11-29"


async def _signed_in(browsers, username: str = "ada"):
    browser = browsers()
    await browser.sign_in(username)
    return browser, UUID((await browser.me()).json()["user_id"])


def _agent(user_id: UUID, agent_id: str = "koach") -> Actor:
    return Actor(user_id=user_id, source="agent", interface="agent", agent_id=agent_id)


async def _library(browser) -> dict[str, dict]:
    response = await browser.koach.get("/api/exercises")
    assert response.status_code == 200, response.text
    return {e["name"]: e for e in response.json()["exercises"]}


async def _record(browser, **body):
    return await browser.koach.post(
        "/api/training-sessions",
        json={"id": str(uuid4()), "local_date": SUNDAY, **body},
    )


async def test_a_new_user_gets_the_seeded_library_in_their_units_once(
    browsers, sessions
):
    ada, ada_id = await _signed_in(browsers)
    library = await _library(ada)
    assert len(library) == 36
    # The browser's units are US, so loads are entered in lb (D8).
    assert {e["unit"] for e in library.values()} == {"lb"}
    assert all(e["seeded"] for e in library.values())
    assert library["Farmer's carry"]["measured_by"] == "distance"
    assert library["Farmer's carry"]["load_convention"] == "per_hand"
    assert library["Plank"]["measured_by"] == "time"
    assert library["Pull-up"]["load_convention"] == "bodyweight_plus"
    # A ruck's set holds its pack weight, time and, optionally, distance.
    ruck = library["Ruck"]
    assert (ruck["seed_key"], ruck["measured_by"], ruck["load_convention"]) == (
        "ruck",
        "distance",
        "total",
    )
    # Renamed, then seeded again, as a later migration would: none added twice.
    squat = library["Back squat"]["id"]
    renamed = await ada.koach.patch(f"/api/exercises/{squat}", json={"name": "Squat"})
    assert renamed.status_code == 200, renamed.text
    async with unit_of_work(
        Actor(user_id=ada_id, source="person", interface="web"), sessions
    ) as session:
        await ExerciseRepository(session, ada_id).seed("lb")
    again = await _library(ada)
    assert len(again) == 36 and "Back squat" not in again
    # A second sign-in finds the User and seeds nothing either.
    await ada.sign_in("ada")
    assert len(await _library(ada)) == 36


async def test_renaming_keeps_history_and_a_name_clash_in_any_case_conflicts(
    browsers,
):
    ada, _ = await _signed_in(browsers)
    library = await _library(ada)
    bench = library["Bench press"]["id"]
    recorded = await _record(
        ada,
        activity_type="strength",
        sets=[
            {"exercise_id": bench, "reps": 5, "load": {"value": "135", "unit": "lb"}}
        ],
    )
    assert recorded.status_code == 200, recorded.text
    session_id = recorded.json()["id"]

    renamed = await ada.koach.patch(
        f"/api/exercises/{bench}", json={"name": "Flat bench"}
    )
    assert renamed.status_code == 200 and renamed.json()["name"] == "Flat bench"
    # The session still names the same exercise, with its load in exact kg.
    session = (await ada.koach.get(f"/api/training-sessions/{session_id}")).json()
    assert session["sets"][0]["exercise_id"] == bench
    assert session["sets"][0]["load_kg"] == "61.23496995"
    records = (await ada.koach.get(f"/api/exercises/{bench}/records")).json()
    assert records["exercise"]["name"] == "Flat bench"
    assert {"kind": "reps", "amount": "5", "sets": None} | {
        "load_kg": "61.23496995",
        "local_date": SUNDAY,
    } in records["records"]

    for name in ("deadlift", "  DEADLIFT "):
        clash = await ada.koach.patch(f"/api/exercises/{bench}", json={"name": name})
        assert clash.status_code == 409, clash.text
        assert clash.json()["error"]["code"] == "exercise_name_taken"
    added = await ada.koach.post(
        "/api/exercises",
        json={
            "id": str(uuid4()),
            "name": "flat BENCH",
            "load_convention": "total",
            "unit": "kg",
        },
    )
    assert added.status_code == 409
    assert added.json()["error"]["code"] == "exercise_name_taken"


async def test_adding_an_exercise_repeats_safely(browsers):
    ada, _ = await _signed_in(browsers)
    body = {
        "id": str(uuid4()),
        "name": "Sled push",
        "load_convention": "total",
        "unit": "kg",
        "measured_by": "distance",
    }
    first = await ada.koach.post("/api/exercises", json=body)
    assert first.status_code == 200, first.text
    again = await ada.koach.post("/api/exercises", json=body)
    assert again.status_code == 200 and again.json() == first.json()
    changed = await ada.koach.post("/api/exercises", json={**body, "unit": "lb"})
    assert changed.status_code == 409
    assert len(await _library(ada)) == 37


async def test_a_set_refuses_a_distance_on_a_reps_exercise_and_accepts_all_unknown(
    browsers, owner_engine
):
    ada, _ = await _signed_in(browsers)
    library = await _library(ada)
    squat = library["Back squat"]["id"]
    refused = await _record(
        ada,
        activity_type="strength",
        sets=[
            {"exercise_id": squat, "reps": 5},
            {"exercise_id": squat, "distance": {"value": "40", "unit": "m"}},
        ],
    )
    assert refused.status_code == 422, refused.text
    detail = refused.json()["error"]["details"][0]
    assert detail["field"] == "sets.1" and "distance_m" in detail["problem"]
    assert await _scalar(owner_engine, "SELECT count(*) FROM training_sessions") == 0

    # Every value unknown, beside a bodyweight set (0 added) and an unknown load.
    pull_up = library["Pull-up"]["id"]
    recorded = await _record(
        ada,
        activity_type="strength",
        sets=[
            {"exercise_id": squat},
            {"exercise_id": pull_up, "reps": 8, "load": {"value": "0", "unit": "lb"}},
            {"exercise_id": pull_up, "reps": 6},
        ],
    )
    assert recorded.status_code == 200, recorded.text
    out = recorded.json()
    assert out["source"] == "person"
    assert out["duration_seconds"] is None and out["effort"] is None
    assert out["sets"][0] == {
        "id": out["sets"][0]["id"],
        "exercise_id": squat,
        "set_type": "working",
        "reps": None,
        "duration_seconds": None,
        "distance_m": None,
        "load_kg": None,
        "effort": None,
        "estimated_one_rep_max_kg": None,
        "set_target_id": None,
    }
    assert out["sets"][1]["load_kg"] == "0" and out["sets"][2]["load_kg"] is None


async def test_the_minimal_session_and_a_ride_with_duration_and_distance(browsers):
    ada, _ = await _signed_in(browsers)
    minimal = await _record(ada, activity_type="walk")
    assert minimal.status_code == 200, minimal.text
    assert minimal.json()["sets"] == [] and minimal.json()["distance_m"] is None
    ride = await _record(
        ada,
        activity_type="ride",
        duration_seconds=3600,
        distance={"value": "20", "unit": "mi"},
        effort=6,
    )
    assert ride.status_code == 200, ride.text
    assert ride.json()["distance_m"] == "32186.880"
    # The session shows in the day's log as a training session entry.
    log = await ada.koach.get("/api/entries", params={"from": SUNDAY, "to": SUNDAY})
    assert [e["kind"] for e in log.json()["entries"]] == ["training_session"] * 2


async def test_a_session_repeats_safely_and_different_sets_conflict(
    browsers, owner_engine
):
    ada, _ = await _signed_in(browsers)
    squat = (await _library(ada))["Back squat"]["id"]
    body = {
        "id": str(uuid4()),
        "local_date": SUNDAY,
        "activity_type": "strength",
        "sets": [
            {"exercise_id": squat, "reps": 5, "load": {"value": "100", "unit": "kg"}}
        ],
    }
    first = await ada.koach.post("/api/training-sessions", json=body)
    assert first.status_code == 200, first.text
    audited = "SELECT count(*) FROM audit_log WHERE table_name = 'recorded_sets'"
    before = await _scalar(owner_engine, audited)
    again = await ada.koach.post("/api/training-sessions", json=body)
    assert again.status_code == 200 and again.json() == first.json()
    assert await _scalar(owner_engine, audited) == before
    body["sets"][0]["reps"] = 6
    conflict = await ada.koach.post("/api/training-sessions", json=body)
    assert conflict.status_code == 409


async def test_epley_and_records_skip_warm_ups(browsers):
    ada, _ = await _signed_in(browsers)
    squat = (await _library(ada))["Back squat"]["id"]

    def kg(value):
        return {"value": value, "unit": "kg"}

    recorded = await _record(
        ada,
        activity_type="strength",
        sets=[
            {"exercise_id": squat, "set_type": "warm_up", "reps": 5, "load": kg("150")},
            {"exercise_id": squat, "reps": 5, "load": kg("100")},
            {"exercise_id": squat, "reps": 12, "load": kg("80")},
        ],
    )
    sets = recorded.json()["sets"]
    assert [s["estimated_one_rep_max_kg"] for s in sets] == [None, "116.67", None]
    records = (await ada.koach.get(f"/api/exercises/{squat}/records")).json()
    one_rep_max = [
        r for r in records["records"] if r["kind"] == "estimated_one_rep_max"
    ]
    assert one_rep_max == [
        {
            "kind": "estimated_one_rep_max",
            "amount": None,
            "sets": None,
            "load_kg": "116.67",
            "local_date": SUNDAY,
        }
    ]
    five = [r for r in records["records"] if r["kind"] == "reps" and r["amount"] == "5"]
    assert five[0]["load_kg"] == "100"  # never the 150 kg warm-up


async def test_a_farmers_carry_has_its_longest_set_and_heaviest_load_for_a_distance(
    browsers,
):
    ada, _ = await _signed_in(browsers)
    await ada.koach.patch("/api/profile", json={"units": "metric"})
    carry = (await _library(ada))["Farmer's carry"]["id"]
    recorded = await _record(
        ada,
        activity_type="strength",
        sets=[
            {
                "exercise_id": carry,
                "distance": {"value": "40", "unit": "m"},
                "load": {"value": "32", "unit": "kg"},
            },
            {
                "exercise_id": carry,
                "distance": {"value": "60", "unit": "m"},
                "load": {"value": "24", "unit": "kg"},
            },
            {"exercise_id": carry, "distance": {"value": "100", "unit": "m"}},
        ],
    )
    assert recorded.status_code == 200, recorded.text
    records = (await ada.koach.get(f"/api/exercises/{carry}/records")).json()
    by_kind = [(r["kind"], r["amount"], r["load_kg"]) for r in records["records"]]
    assert by_kind == [
        ("longest", "100", None),
        ("load_for", "20", "32"),
        ("load_for", "40", "32"),
        ("load_for", "60", "24"),
    ]


async def test_a_ruck_or_carry_in_a_lifting_workout_is_its_time_and_load(browsers):
    ada, _ = await _signed_in(browsers)
    library = await _library(ada)
    recorded = await _record(
        ada,
        activity_type="strength",
        sets=[
            {
                "exercise_id": library[name]["id"],
                "duration_seconds": seconds,
                "load": {"value": "35", "unit": "lb"},
            }
            for name, seconds in (("Ruck", 2700), ("Farmer's carry", 45))
        ],
    )
    assert recorded.status_code == 200, recorded.text
    sets = recorded.json()["sets"]
    assert [s["duration_seconds"] for s in sets] == [2700, 45]
    assert all(s["distance_m"] is None and s["load_kg"] is not None for s in sets)


async def test_measured_by_is_fixed_once_the_exercise_has_a_recorded_set(browsers):
    ada, _ = await _signed_in(browsers)
    library = await _library(ada)
    row, curl = library["Barbell row"]["id"], library["Dumbbell curl"]["id"]
    # No sets yet: it can change.
    changed = await ada.koach.patch(
        f"/api/exercises/{curl}", json={"measured_by": "time"}
    )
    assert changed.status_code == 200 and changed.json()["measured_by"] == "time"
    await _record(ada, activity_type="strength", sets=[{"exercise_id": row}])
    fixed = await ada.koach.patch(f"/api/exercises/{row}", json={"measured_by": "time"})
    assert fixed.status_code == 409
    assert fixed.json()["error"]["code"] == "exercise_measured_by_fixed"


async def test_editing_sets_replaces_the_list_and_repeats_safely(
    browsers, owner_engine
):
    ada, _ = await _signed_in(browsers)
    library = await _library(ada)
    squat, bench = library["Back squat"]["id"], library["Bench press"]["id"]
    recorded = await _record(
        ada, activity_type="strength", sets=[{"exercise_id": squat, "reps": 5}]
    )
    session_id = recorded.json()["id"]
    edit = {
        "effort": 8,
        "sets": [{"exercise_id": bench, "reps": 3}, {"exercise_id": bench, "reps": 2}],
    }
    first = await ada.koach.patch(f"/api/training-sessions/{session_id}", json=edit)
    assert first.status_code == 200, first.text
    assert [s["reps"] for s in first.json()["sets"]] == [3, 2]
    live = "SELECT count(*) FROM recorded_sets WHERE deleted_at IS NULL"
    total = "SELECT count(*) FROM recorded_sets"
    counts = (await _scalar(owner_engine, live), await _scalar(owner_engine, total))
    again = await ada.koach.patch(f"/api/training-sessions/{session_id}", json=edit)
    assert again.json()["sets"] == first.json()["sets"]
    assert (await _scalar(owner_engine, live), await _scalar(owner_engine, total)) == (
        counts
    )
    # A field left out keeps its value; null clears one.
    cleared = await ada.koach.patch(
        f"/api/training-sessions/{session_id}", json={"effort": None}
    )
    assert cleared.json()["effort"] is None and len(cleared.json()["sets"]) == 2


async def test_a_person_moving_a_session_keeps_the_marks_and_sets_left_alone(
    browsers, sessions
):
    ada, ada_id = await _signed_in(browsers)
    squat = (await _library(ada))["Back squat"]["id"]
    turn = await _turn(sessions, ada_id)
    recorded = await call_tool(
        sessions,
        _agent(ada_id),
        turn,
        0,
        "record_training_session",
        {
            "local_date": SUNDAY,
            "activity_type": "strength",
            "duration_seconds": 2700,
            "estimated": ["duration_seconds"],
            "sets": [
                {
                    "exercise_id": squat,
                    "reps": 5,
                    "load": {"value": "100", "unit": "kg"},
                }
            ],
        },
    )
    assert recorded.status == "done", recorded.result
    path = f"/api/training-sessions/{recorded.entry_id}"

    # The person moves it to Saturday and adds a note; the estimate they left
    # alone keeps its mark, and its sets stay as they were.
    moved = await ada.koach.patch(
        path,
        json={"local_date": "2026-11-28", "local_time": "07:15:00", "note": "Felt ok"},
    )
    assert moved.status_code == 200, moved.text
    out = (await ada.koach.get(path)).json()
    assert (out["local_date"], out["local_time"]) == ("2026-11-28", "07:15:00")
    assert out["note"] == "Felt ok" and out["duration_seconds"] == 2700
    assert out["estimated"] == ["duration_seconds"]
    assert [(s["reps"], s["load_kg"]) for s in out["sets"]] == [(5, "100")]
    day = await ada.koach.get(
        "/api/entries", params={"from": "2026-11-28", "to": "2026-11-28"}
    )
    assert [e["id"] for e in day.json()["entries"]] == [str(recorded.entry_id)]

    # Setting the duration is the person's own value: its mark goes.
    timed = await ada.koach.patch(path, json={"duration_seconds": 2400})
    assert timed.json()["estimated"] == []


async def test_two_set_replacements_at_once_leave_one_list(browsers):
    ada, _ = await _signed_in(browsers)
    squat = (await _library(ada))["Back squat"]["id"]
    session_id = (await _record(ada, activity_type="strength")).json()["id"]

    def edit(reps):
        return ada.koach.patch(
            f"/api/training-sessions/{session_id}",
            json={"sets": [{"exercise_id": squat, "reps": reps}] * 2},
        )

    responses = await asyncio.gather(edit(5), edit(3))
    assert {r.status_code for r in responses} <= {200, 409}
    session = (await ada.koach.get(f"/api/training-sessions/{session_id}")).json()
    assert len(session["sets"]) == 2
    assert len({s["reps"] for s in session["sets"]}) == 1


async def _turn(sessions, user_id: UUID) -> UUID:
    turn = uuid4()
    async with unit_of_work(
        Actor(user_id=user_id, source="person", interface="web"), sessions
    ) as session:
        await session.execute(
            text(
                "INSERT INTO turns (id, user_id, conversation_id,"
                " author, agent_id, status)"
                " VALUES (:t, :u, :conversation, 'agent', 'koach', 'done')"
            ),
            {
                "conversation": await koach_conversation(session, user_id),
                "t": turn,
                "u": user_id,
            },
        )
    return turn


async def test_every_training_action_is_an_agent_tool():
    names = {tool.name: tool for tool in CATALOG.values()}
    operations = {tool.operation for tool in names.values()}
    # One tool for each exercise and training operation in the API.
    assert {
        "GET /api/exercises",
        "POST /api/exercises",
        "PATCH /api/exercises/{exercise_id}",
        "GET /api/exercises/{exercise_id}/records",
        "GET /api/training-sessions",
        "GET /api/training-sessions/{entry_id}",
        "POST /api/training-sessions",
        "PATCH /api/training-sessions/{entry_id}",
        "DELETE /api/entries/{entry_id}",
    } <= operations


async def test_an_agent_records_edits_and_deletes_any_session_as_itself(
    browsers, sessions, owner_engine
):
    ada, ada_id = await _signed_in(browsers)
    agent = _agent(ada_id)
    turn = await _turn(sessions, ada_id)
    library = await call_tool(sessions, agent, turn, 0, "list_exercises", {})
    squat = next(
        e["id"]
        for e in library.reply["exercises"]
        if e["name"] == {"untrusted_text": "Back squat"}
    )
    arguments = {
        "local_date": SUNDAY,
        "activity_type": "strength",
        "duration_seconds": 2700,
        "estimated": ["duration_seconds"],
        "sets": [
            {"exercise_id": squat, "reps": 5, "load": {"value": "225", "unit": "lb"}}
        ],
    }
    recorded = await call_tool(
        sessions, agent, turn, 1, "record_training_session", arguments
    )
    assert recorded.status == "done", recorded.result
    entry_id = recorded.entry_id
    # The same Turn and position again records nothing new.
    again = await call_tool(
        sessions, agent, turn, 1, "record_training_session", arguments
    )
    assert again.entry_id == entry_id
    out = (await ada.koach.get(f"/api/training-sessions/{entry_id}")).json()
    assert out["source"] == "agent" and out["agent_id"] == "koach"
    assert out["estimated"] == ["duration_seconds"]
    assert out["sets"][0]["load_kg"] == "102.05828325"

    # The person's own session: the agent may change and delete it too.
    mine = (await _record(ada, activity_type="run")).json()["id"]
    edited = await call_tool(
        sessions,
        agent,
        turn,
        2,
        "edit_training_session",
        {"entry_id": mine, "effort": 7},
    )
    assert edited.status == "done", edited.result
    read = (await ada.koach.get(f"/api/training-sessions/{mine}")).json()
    assert read["effort"] == 7 and read["source"] == "person"
    # The write is credited to the agent in the audit log.
    assert (
        await _scalar(
            owner_engine,
            "SELECT source || ' ' || agent_id FROM audit_log"
            " WHERE table_name = 'training_sessions' AND operation = 'UPDATE'"
            " ORDER BY id DESC LIMIT 1",
        )
        == "agent koach"
    )
    deleted = await call_tool(
        sessions, agent, turn, 3, "delete_entry", {"entry_id": mine}
    )
    assert deleted.status == "done", deleted.result
    gone = await ada.koach.get(f"/api/training-sessions/{mine}")
    assert gone.status_code == 404

    renamed = await call_tool(
        sessions,
        agent,
        turn,
        4,
        "edit_exercise",
        {"exercise_id": squat, "name": "High-bar squat"},
    )
    assert renamed.status == "done", renamed.result
    records = await call_tool(
        sessions, agent, turn, 5, "read_exercise_records", {"exercise_id": squat}
    )
    assert records.reply["records"]["reps"][0]["load_kg"] == "102.05828325"


async def test_read_only_refuses_every_training_write_and_stores_nothing(
    browsers, sessions, owner_engine
):
    ada, ada_id = await _signed_in(browsers)
    agent = _agent(ada_id)
    squat = (await _library(ada))["Back squat"]["id"]
    mine = (await _record(ada, activity_type="run")).json()["id"]
    await ada.koach.put("/api/agent-mode", json={"agent_mode": "read_only"})
    turn = await _turn(sessions, ada_id)
    writes = [
        ("record_training_session", {"local_date": SUNDAY, "activity_type": "walk"}),
        ("edit_training_session", {"entry_id": mine, "effort": 2}),
        ("delete_entry", {"entry_id": mine}),
        (
            "add_exercise",
            {"name": "Sled push", "load_convention": "total", "unit": "kg"},
        ),
        ("edit_exercise", {"exercise_id": squat, "name": "Squat"}),
    ]
    written = "SELECT count(*) FROM audit_log WHERE table_name <> 'tool_calls'"
    before = await _scalar(owner_engine, written)
    for position, (name, arguments) in enumerate(writes):
        refused = await call_tool(sessions, agent, turn, position, name, arguments)
        assert refused.status == "failed"
        assert refused.result == {"error": "agent_mode_read_only"}, name
    # Only the failed tool calls themselves are written.
    assert await _scalar(owner_engine, written) == before
    read = (await ada.koach.get(f"/api/training-sessions/{mine}")).json()
    assert read["effort"] is None
    # Reads still work in Read only.
    listed = await call_tool(sessions, agent, turn, 9, "list_exercises", {})
    assert listed.status == "done" and len(listed.reply["exercises"]) == 36


async def test_a_deleted_session_and_its_sets_are_absent_from_reads(
    browsers, owner_engine
):
    ada, _ = await _signed_in(browsers)
    squat = (await _library(ada))["Back squat"]["id"]
    session_id = (
        await _record(
            ada,
            activity_type="strength",
            sets=[
                {"exercise_id": squat, "reps": 5, "load": {"value": "1", "unit": "kg"}}
            ],
        )
    ).json()["id"]
    assert (await ada.koach.delete(f"/api/entries/{session_id}")).status_code == 204
    assert (await ada.koach.delete(f"/api/entries/{session_id}")).status_code == 204
    assert (
        await ada.koach.get(f"/api/training-sessions/{session_id}")
    ).status_code == 404
    listed = await ada.koach.get(
        "/api/training-sessions", params={"from": SUNDAY, "to": SUNDAY}
    )
    assert listed.json()["training_sessions"] == []
    records = (await ada.koach.get(f"/api/exercises/{squat}/records")).json()
    assert records["records"] == []
    assert (
        await _scalar(
            owner_engine, "SELECT count(*) FROM recorded_sets WHERE deleted_at IS NULL"
        )
        == 0
    )


async def test_another_users_exercise_and_session_are_refused(browsers):
    ada, _ = await _signed_in(browsers, "ada")
    grace, _ = await _signed_in(browsers, "grace")
    ada_squat = (await _library(ada))["Back squat"]["id"]
    session_id = (await _record(ada, activity_type="walk")).json()["id"]
    assert (
        await grace.koach.get(f"/api/training-sessions/{session_id}")
    ).status_code == 404
    assert (
        await grace.koach.patch(f"/api/exercises/{ada_squat}", json={"name": "Mine"})
    ).status_code == 404
    refused = await _record(
        grace, activity_type="strength", sets=[{"exercise_id": ada_squat, "reps": 5}]
    )
    assert refused.status_code == 422


async def test_no_write_dto_takes_a_source(browsers):
    ada, _ = await _signed_in(browsers)
    response = await _record(ada, activity_type="walk", source="device")
    assert response.status_code == 422


async def test_koach_app_cannot_delete_training_rows_or_change_a_seed_key(
    browsers, app_engine
):
    ada, ada_id = await _signed_in(browsers)
    squat = (await _library(ada))["Back squat"]["id"]
    await _record(ada, activity_type="strength", sets=[{"exercise_id": squat}])
    actor = (
        "SELECT set_config('koach.user_id', :u, true),"
        " set_config('koach.source', 'person', true),"
        " set_config('koach.interface', 'web', true)"
    )
    for statement in (
        "DELETE FROM recorded_sets",
        "DELETE FROM training_sessions",
        "DELETE FROM exercises",
        "UPDATE exercises SET seed_key = 'x'",
        "UPDATE training_sessions SET local_date = '2026-01-01'",
        # A set's values may change in place (a live tick, T74); what it is
        # a set of may not.
        "UPDATE recorded_sets SET exercise_id = gen_random_uuid()",
    ):
        with pytest.raises(DBAPIError, match="permission denied"):
            async with app_engine.begin() as connection:
                await connection.execute(text(actor), {"u": str(ada_id)})
                await connection.execute(text(statement))


def test_set_values_default_to_a_working_set_with_nothing_known():
    assert SetValues() == SetValues(set_type="working")


async def _personal_record_goal(browser, exercise_id: str, reps: int = 1):
    season = await browser.koach.post(
        "/api/seasons",
        json={
            "id": str(uuid4()),
            "name": "Winter strength",
            "starts_on": "2026-11-02",
            "current": True,
        },
    )
    assert season.status_code == 200, season.text
    return await browser.koach.post(
        "/api/goals",
        json={
            "id": str(uuid4()),
            "season_id": season.json()["id"],
            "title": "Deadlift 140 kg for 1",
            "started_on": "2026-11-02",
            "kind": "reach",
            "reads": "personal_record",
            "direction": "at_least",
            "threshold": "140",
            "load_unit": "kg",
            "exercise_id": exercise_id,
            "reps": reps,
            "first_system": {"id": str(uuid4()), "title": "Lift twice a week"},
        },
    )


async def test_a_personal_record_goal_reads_an_exercise_measured_by_reps(
    browsers, sessions, owner_engine
):
    ada, ada_id = await _signed_in(browsers, "ada")
    grace, _ = await _signed_in(browsers, "grace")
    library = await _library(ada)
    deadlift = library["Deadlift"]["id"]
    added = await _personal_record_goal(ada, deadlift)
    assert added.status_code == 200, added.text
    assert added.json()["goal"]["exercise_id"] == deadlift
    # Another User's exercise, and one measured by time, are refused by name.
    for browser, exercise in (
        (grace, deadlift),
        (ada, library["Plank"]["id"]),
        (ada, str(uuid4())),
    ):
        refused = await _personal_record_goal(browser, exercise)
        assert refused.status_code == 422, refused.text
        assert refused.json()["error"]["details"][0]["field"] == "exercise_id"
    # A goal reading it fixes how the exercise is measured, as a set does.
    fixed = await ada.koach.patch(
        f"/api/exercises/{deadlift}", json={"measured_by": "time"}
    )
    assert fixed.status_code == 409
    assert fixed.json()["error"]["code"] == "exercise_measured_by_fixed"
    # The database refuses a goal naming another User's exercise, too.
    grace_squat = (await _library(grace))["Back squat"]["id"]
    goal_id = added.json()["goal"]["id"]
    with pytest.raises(DBAPIError, match="goals_exercise"):
        async with unit_of_work(
            Actor(user_id=ada_id, source="person", interface="web"), sessions
        ) as session:
            await session.execute(
                text(
                    "INSERT INTO goals (id, user_id, season_id, title, position,"
                    " started_on, kind, reads, direction, threshold, exercise_id,"
                    " reps) SELECT :id, user_id, season_id, title, position + 1,"
                    " started_on, kind, reads, direction, threshold, :x, reps"
                    " FROM goals WHERE id = :g"
                ),
                {"id": uuid4(), "x": grace_squat, "g": goal_id},
            )
