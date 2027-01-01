"""Recording a session from its plan (T73, core refactor plan 1.3 and §4).

Signs in through the real Keycloak and runs as koach_app with its production
grants. The agent case runs a real Turn on the scripted model. All data is
synthetic.
"""

from decimal import Decimal
from uuid import uuid4

import pytest
from pydantic_ai.messages import ToolCallPart

from koach.services.tools import call_tool
from tests.integration import test_agent_instructions, test_auth
from tests.integration.test_goal_links import _season_goals
from tests.integration.test_training import _agent, _library, _signed_in, _turn

_scalar = test_auth._scalar
_sign_in_settings = test_auth._sign_in_settings
app = test_auth.app
browsers = test_auth.browsers
sessions = test_auth.sessions
run_turn = test_agent_instructions.run_turn
_no_reply_left_running = test_agent_instructions._no_reply_left_running

pytestmark = pytest.mark.anyio

LB = Decimal("0.45359237")
DAY = "2026-12-02"
SETS = "SELECT count(*) FROM recorded_sets WHERE user_id = :u AND deleted_at IS NULL"


async def _ok(response) -> dict:
    assert response.status_code == 200, response.text
    return response.json()


def _lb(value: str) -> dict:
    return {"value": value, "unit": "lb"}


async def _upper_a(ada, library: dict, day: str = DAY, **extra) -> dict:
    """Upper A: bench 3 × 5 @ 175, chin-up 3 × 4–6 at bodyweight, OHP 3 × 8 @ 95."""
    return await _ok(
        await ada.koach.post(
            "/api/planned-workouts",
            json={
                "id": str(uuid4()),
                "local_date": day,
                "name": "Upper A",
                "activity_type": "strength",
                "exercises": [
                    {
                        "exercise_id": library["Bench press"]["id"],
                        "sets": [{"reps_min": 5, "reps_max": 5, "load": _lb("175")}]
                        * 3,
                    },
                    {
                        "exercise_id": library["Chin-up"]["id"],
                        "sets": [{"reps_min": 4, "reps_max": 6, "load": _lb("0")}] * 3,
                    },
                    {
                        "exercise_id": library["Overhead press"]["id"],
                        "sets": [{"reps_min": 8, "reps_max": 8, "load": _lb("95")}] * 3,
                    },
                ],
                **extra,
            },
        )
    )


def _targets(plan: dict) -> list[str]:
    return [s["id"] for e in plan["workout"]["exercises"] for s in e["sets"]]


async def test_did_upper_a_bench_3_was_4_records_9_sets_8_from_the_plan(
    browsers, sessions, owner_engine, run_turn
):
    """Through Tell Koach: the agent sends only the difference."""
    ada, user_id = await _signed_in(browsers)
    library = await _library(ada)
    goals = await _season_goals(ada)
    plan = await _upper_a(ada, library, focus_goal_id=goals["bench"])
    bench = library["Bench press"]["id"]

    seen = await run_turn(
        sessions,
        user_id,
        ToolCallPart(
            "record_session_from_plan",
            {
                "plan_item_id": plan["id"],
                "changes": [{"exercise_id": bench, "set": 3, "reps": 4}],
            },
        ),
        "Recorded Upper A: bench set 3 was 4. How many chin-ups each set?",
        said="Did Upper A, bench 3 was 4",
    )

    item = await _ok(await ada.koach.get(f"/api/plan-items/{plan['id']}"))
    assert item["outcome"]["outcome"] == "partly_done"
    assert item["outcome"]["source"] == "agent"
    session = await _ok(
        await ada.koach.get(f"/api/training-sessions/{item['outcome']['entry_id']}")
    )
    sets = session["sets"]
    assert len(sets) == 9
    # Each set answers its target, in the plan's order.
    assert [s["set_target_id"] for s in sets] == _targets(plan)
    assert [s["reps"] for s in sets] == [5, 5, 4, None, None, None, 8, 8, 8]
    # The bench load is the plan's 175 lb, exactly; chin-ups are bodyweight.
    assert {Decimal(s["load_kg"]) for s in sets[:3]} == {175 * LB}
    assert {Decimal(s["load_kg"]) for s in sets[3:6]} == {Decimal(0)}
    # It counts toward the plan's focus (T72).
    assert [(g["goal_id"], g["is_focus"]) for g in session["goals"]][0] == (
        goals["bench"],
        True,
    )

    # The agent was told which values came from the plan and what's unknown.
    (returned,) = seen.returns()
    told = returned.model_response_object()
    accounts = [(s["changed"], s["unknown"]) for s in told["sets"]]
    assert accounts.count(([], [])) == 5  # the other bench sets and OHP
    assert accounts[2] == (["reps"], [])  # bench set 3, the one change
    assert accounts[3:6] == [([], ["reps"])] * 3  # the 4–6 range, never guessed
    assert sum(1 for changed, _ in accounts if not changed) == 8
    assert told["suggested_outcome"] == "partly_done"
    assert told["misses"] == [
        {
            "exercise_id": bench,
            "set": 3,
            "kind": "reps",
            "planned": "5",
            "actual": "4",
            "split": None,
        }
    ]


async def test_did_it_as_planned_suggests_done_and_finish_edits_save_as_koach_app(
    browsers, owner_engine
):
    """Finish: confirm or change the outcome, set effort, change Counts toward.

    Runs as koach_app with production's grants: entry_goals is SELECT,
    INSERT and UPDATE (deleted_at) only, and every edit here passes.
    """
    ada, user_id = await _signed_in(browsers)
    library = await _library(ada)
    goals = await _season_goals(ada)
    plan = await _upper_a(ada, library, focus_goal_id=goals["bench"])
    entry_id = str(uuid4())
    body = {"id": entry_id}
    found = await _ok(
        await ada.koach.post(f"/api/planned-workouts/{plan['id']}/record", json=body)
    )
    assert found["suggested_outcome"] == "done"
    assert found["misses"] == []
    assert found["plan_item"]["outcome"]["outcome"] == "done"
    assert len(found["session"]["sets"]) == 9
    assert [s["unknown"] for s in found["sets"]][3:6] == [["reps"]] * 3

    # The same request again records nothing more and returns the same session.
    again = await _ok(
        await ada.koach.post(f"/api/planned-workouts/{plan['id']}/record", json=body)
    )
    assert again["session"]["id"] == entry_id
    assert await _scalar(owner_engine, SETS, u=user_id) == 9

    # Finish: Partly done, effort 8, focus moves from bench to squat, then No goal.
    marked = await _ok(
        await ada.koach.put(
            f"/api/plan-items/{plan['id']}/outcome",
            json={"outcome": "partly_done", "entry_id": entry_id},
        )
    )
    assert marked["outcome"]["outcome"] == "partly_done"
    await _ok(
        await ada.koach.patch(f"/api/training-sessions/{entry_id}", json={"effort": 8})
    )
    moved = await _ok(
        await ada.koach.put(
            f"/api/entries/{entry_id}/goals",
            json={"focus_goal_id": goals["squat"], "goal_ids": [goals["bench"]]},
        )
    )
    assert [(g["goal_id"], g["is_focus"]) for g in moved["goals"]] == [
        (goals["squat"], True),
        (goals["bench"], False),
    ]
    none = await _ok(
        await ada.koach.put(f"/api/entries/{entry_id}/goals", json={"none": True})
    )
    assert (none["goal_links"], none["goals"]) == ("none", [])

    # Recorded once: the plan can't be recorded again.
    twice = await ada.koach.post(
        f"/api/planned-workouts/{plan['id']}/record", json={"id": str(uuid4())}
    )
    assert twice.status_code == 409
    assert twice.json()["error"]["code"] == "plan_item_recorded"


async def test_a_percentage_load_resolves_for_that_days_training_max(browsers):
    ada, _ = await _signed_in(browsers)
    squat = (await _library(ada))["Back squat"]["id"]
    for day, lb in (("2026-11-01", "300"), ("2026-12-03", "320")):
        await _ok(
            await ada.koach.put(
                f"/api/exercises/{squat}/training-maxes/{day}",
                json={"load": _lb(lb)},
            )
        )

    async def recorded(day: str) -> Decimal:
        plan = await _ok(
            await ada.koach.post(
                "/api/planned-workouts",
                json={
                    "id": str(uuid4()),
                    "local_date": day,
                    "name": "Squat day",
                    "activity_type": "strength",
                    "exercises": [
                        {
                            "exercise_id": squat,
                            "sets": [
                                {"reps_min": 5, "reps_max": 5, "load_percent": "75"}
                            ],
                        }
                    ],
                },
            )
        )
        found = await _ok(
            await ada.koach.post(
                f"/api/planned-workouts/{plan['id']}/record", json={"id": str(uuid4())}
            )
        )
        (only,) = found["session"]["sets"]
        assert found["sets"][0]["from_plan"] == ["reps", "load_kg"]
        return Decimal(only["load_kg"])

    # 75% of the 300 lb in force on 2 Dec, not the 320 lb from 3 Dec.
    assert await recorded("2026-12-02") == 225 * LB
    assert await recorded("2026-12-04") == 240 * LB


async def _tempo(ada, library: dict) -> dict:
    """Warm-up mile, 2 × 1 mi @ 7:35–7:45/mi with a 2:00 jog, cool-down mile."""
    mile = {"value": "1", "unit": "mi"}
    pace = {"min_seconds": "455", "max_seconds": "465", "unit": "mi"}
    rep = {"distance": mile, "pace": pace, "label": "rep"}
    return await _ok(
        await ada.koach.post(
            "/api/planned-workouts",
            json={
                "id": str(uuid4()),
                "local_date": DAY,
                "name": "Tempo",
                "activity_type": "run",
                "exercises": [
                    {
                        "exercise_id": library["Run"]["id"],
                        "sets": [
                            {
                                "distance": mile,
                                "label": "warm_up",
                                "set_type": "warm_up",
                            },
                            rep,
                            {"duration_seconds": 120, "label": "jog"},
                            rep,
                            {"distance": mile, "label": "cool_down"},
                        ],
                    }
                ],
            },
        )
    )


async def test_a_run_records_its_segments_and_a_slow_rep_suggests_partly_done(
    browsers,
):
    ada, _ = await _signed_in(browsers)
    library = await _library(ada)
    run = library["Run"]["id"]
    assert library["Run"]["measured_by"] == "distance"

    # Did it as planned: the distances, each time unknown, never guessed.
    plan = await _tempo(ada, library)
    target = plan["workout"]["exercises"][0]["sets"][1]
    assert target["label"] == "rep"
    # 7:35/mi stored per km; it reads back as 455 s/mi to the second.
    mile = Decimal("1.609344")
    assert round(Decimal(target["pace_min_s_per_km"]) * mile) == 455
    planned = await _ok(
        await ada.koach.post(
            f"/api/planned-workouts/{plan['id']}/record", json={"id": str(uuid4())}
        )
    )
    assert planned["session"]["duration_seconds"] is None
    # The jog was planned by time, so the run's distance is unknown too.
    assert planned["session"]["distance_m"] is None
    assert [s["unknown"] for s in planned["sets"]] == [
        ["duration_seconds"],
        ["duration_seconds"],
        ["distance_m"],
        ["duration_seconds"],
        ["duration_seconds"],
    ]
    assert planned["suggested_outcome"] == "done"

    # Record run: every segment timed, the jog's distance given; rep 2 at 7:52.
    plan = await _tempo(ada, library)
    times = {1: 470, 2: 458, 4: 472, 5: 500}
    changes = [
        {"exercise_id": run, "set": n, "duration_seconds": s} for n, s in times.items()
    ]
    changes.append(
        {
            "exercise_id": run,
            "set": 3,
            "distance": {"value": "400", "unit": "m"},
        }
    )
    found = await _ok(
        await ada.koach.post(
            f"/api/planned-workouts/{plan['id']}/record",
            json={"id": str(uuid4()), "changes": changes},
        )
    )
    session = found["session"]
    # The session is the segments' sums, so it reads as a timed run.
    assert session["duration_seconds"] == 470 + 458 + 120 + 472 + 500
    assert Decimal(session["distance_m"]) == 4 * mile * 1000 + 400
    assert found["suggested_outcome"] == "partly_done"
    (miss,) = found["misses"]
    assert (miss["set"], miss["kind"]) == (4, "pace")
    # 472 s over a mile is 293.3 s/km, slower than 7:45/mi (288.9 s/km).
    assert Decimal(miss["actual"]) == Decimal("293.3")
    assert found["sets"][1]["stated"] == ["duration_seconds"]
    assert found["plan_item"]["outcome"]["outcome"] == "partly_done"


async def test_a_planned_ruck_records_its_pack_weight_and_time_without_a_distance(
    browsers,
):
    ada, _ = await _signed_in(browsers)
    ruck = (await _library(ada))["Ruck"]["id"]
    plan = await _ok(
        await ada.koach.post(
            "/api/planned-workouts",
            json={
                "id": str(uuid4()),
                "local_date": DAY,
                "name": "Ruck",
                "activity_type": "ruck",
            },
        )
    )
    # Record ruck: 45 minutes with 35 lb, the distance not said.
    found = await _ok(
        await ada.koach.post(
            f"/api/planned-workouts/{plan['id']}/record",
            json={
                "id": str(uuid4()),
                "changes": [
                    {"exercise_id": ruck, "duration_seconds": 2700, "load": _lb("35")}
                ],
            },
        )
    )
    session = found["session"]
    assert session["activity_type"] == "ruck"
    # The session's time is the Ruck set's; its distance stays unknown (1.1).
    assert session["duration_seconds"] == 2700
    assert session["distance_m"] is None
    (recorded,) = session["sets"]
    assert recorded["exercise_id"] == ruck
    assert Decimal(recorded["load_kg"]) == 35 * LB
    assert recorded["distance_m"] is None
    assert found["plan_item"]["outcome"]["outcome"] == "done"


async def test_auto_names_its_choices_and_read_only_refuses_it(
    browsers, sessions, owner_engine
):
    ada, user_id = await _signed_in(browsers)
    library = await _library(ada)
    first = await _upper_a(ada, library)
    second = await _upper_a(ada, library)
    turn = await _turn(sessions, user_id)
    args = {"plan_item_id": "auto", "local_date": DAY, "activity_type": "strength"}
    called = await call_tool(
        sessions, _agent(user_id), turn, 0, "record_session_from_plan", args
    )
    assert called.status == "failed"
    assert called.result["error"] == "plan_item_not_found"
    assert set(called.result["choices"]) == {first["id"], second["id"]}

    await ada.koach.delete(f"/api/plan-items/{second['id']}")
    mode = await ada.koach.put("/api/agent-mode", json={"agent_mode": "read_only"})
    assert mode.status_code == 200
    refused = await call_tool(
        sessions, _agent(user_id), turn, 1, "record_session_from_plan", args
    )
    assert (refused.status, refused.result) == (
        "failed",
        {"error": "agent_mode_read_only"},
    )
    # In Ask first, "auto" without a date is refused, not a crash, and with
    # one the offer names the workout it found and Apply records that one.
    await ada.koach.put("/api/agent-mode", json={"agent_mode": "ask_first"})
    undated = {"plan_item_id": "auto", "activity_type": "strength"}
    unnamed = await call_tool(
        sessions, _agent(user_id), turn, 2, "record_session_from_plan", undated
    )
    assert (unnamed.status, unnamed.result["error"]) == ("failed", "validation_failed")
    offered = await call_tool(
        sessions, _agent(user_id), turn, 3, "record_session_from_plan", args
    )
    assert offered.reply["offered"] is True, offered.reply
    assert offered.reply["line"]["untrusted_text"].startswith("Record “Upper A”")
    pinned = await _scalar(
        owner_engine,
        "SELECT input->>'plan_item_id' FROM offer_writes"
        " WHERE tool = 'record_session_from_plan'",
    )
    assert pinned == first["id"]

    await ada.koach.put("/api/agent-mode", json={"agent_mode": "apply_directly"})
    done = await call_tool(
        sessions, _agent(user_id), turn, 4, "record_session_from_plan", args
    )
    assert done.status == "done", done.reply
    assert done.result["fulfilled"] == first["id"]
