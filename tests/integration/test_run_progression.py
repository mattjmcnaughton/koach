"""Run progression (T85, core refactor plan 4.5).

A finished run that answered planned reps with pace ranges, each timed, and
that a progression rule fits, queues one suggestion run; the stub model plays
Koach (T05), never a real model. "Tempo" is warm-up mile, 4 × 1 mi @
7:35–7:45/mi with 2:00 jogs, cool-down mile, planned from its template on Mon
7 and Mon 14 Dec 2026, with an "Easy run" on Thu 10 Dec between them. Paces
and lines are written by hand. All data is synthetic.

A steady run ("Steady", one rep of 5 mi @ 8:45–9:15/mi) is judged by its mile
splits: one slow mile misses its pace, and splits make its pace known.
"""

from datetime import date
from decimal import Decimal
from uuid import uuid4

import pytest
from pydantic_ai.messages import ToolCallPart
from sqlalchemy import text

from koach.services import conversation, suggestion_runs
from koach.services.models_stub import scripted_model
from koach.services.tools import call_tool
from koach.services.unit_of_work import Actor
from tests.integration import test_suggestion_runs
from tests.integration.conversations import all_turns
from tests.integration.test_templates import _ok
from tests.integration.test_training import _agent, _library, _signed_in, _turn

app = test_suggestion_runs.app
_sign_in_settings = test_suggestion_runs._sign_in_settings
browsers = test_suggestion_runs.browsers
sessions = test_suggestion_runs.sessions
catalog = test_suggestion_runs.catalog
gate = test_suggestion_runs.gate
suggestion_model = test_suggestion_runs.suggestion_model
_nothing_left_running = test_suggestion_runs._nothing_left_running
_runs = test_suggestion_runs._runs
_ended = test_suggestion_runs._ended
_suggestion_turns = test_suggestion_runs._suggestion_turns
_wait_until = test_suggestion_runs._wait_until

pytestmark = pytest.mark.anyio

# A line names a day outside the current year with its year.
_YEAR_2026 = "" if date.today().year == 2026 else " 2026"

MONDAY, THURSDAY, NEXT_MONDAY = "2026-12-07", "2026-12-10", "2026-12-14"
MILE = Decimal("1.609344")
RULE = "drop target pace 5 s/mi when every rep is on pace; hold when one is slow"
# Segment numbers of the four reps, among the Run exercise's nine segments.
REPS = (2, 4, 6, 8)


def _pace(low: int, high: int) -> dict:
    return {"min_seconds": str(low), "max_seconds": str(high), "unit": "mi"}


def _tempo_sets(low: int = 455, high: int = 465) -> list[dict]:
    mile = {"value": "1", "unit": "mi"}
    rep = {"distance": mile, "pace": _pace(low, high), "label": "rep"}
    jog = {"duration_seconds": 120, "label": "jog"}
    return [
        {"distance": mile, "label": "warm_up", "set_type": "warm_up"},
        rep,
        jog,
        rep,
        jog,
        rep,
        jog,
        rep,
        {"distance": mile, "label": "cool_down"},
    ]


async def _week(ada) -> dict:
    """Tempo on 7 and 14 Dec and an Easy run on 10 Dec, from their templates."""
    await _ok(await ada.koach.patch("/api/profile", json={"units": "us"}))
    run = (await _library(ada))["Run"]["id"]
    tempo = await _ok(
        await ada.koach.post(
            "/api/templates",
            json={
                "id": str(uuid4()),
                "name": "Tempo",
                "activity_type": "run",
                "exercises": [{"exercise_id": run, "sets": _tempo_sets()}],
            },
        )
    )
    easy = await _ok(
        await ada.koach.post(
            "/api/templates",
            json={
                "id": str(uuid4()),
                "name": "Easy run",
                "activity_type": "run",
                "exercises": [
                    {
                        "exercise_id": run,
                        "sets": [{"distance": {"value": "4", "unit": "mi"}}],
                    }
                ],
            },
        )
    )
    planned = {}
    for day, template in ((MONDAY, tempo), (THURSDAY, easy), (NEXT_MONDAY, tempo)):
        item = await _ok(
            await ada.koach.post(
                "/api/planned-workouts",
                json={
                    "id": str(uuid4()),
                    "local_date": day,
                    "template_id": template["id"],
                },
            )
        )
        planned[day] = item["id"]
    return {
        "run": run,
        "tempo_exercise": tempo["exercises"][0]["id"],
        "first": planned[MONDAY],
        "easy": planned[THURSDAY],
        "next": planned[NEXT_MONDAY],
    }


async def _rule(ada, scope: dict) -> None:
    await _ok(
        await ada.koach.put(
            "/api/progression-rules",
            json={"id": str(uuid4()), "scope": scope, "text": RULE},
        )
    )


async def _record(ada, ids: dict, item: str, times: dict[int, int], entry_id=None):
    """Record the planned run with these segment times (by segment number)."""
    return await _ok(
        await ada.koach.post(
            f"/api/planned-workouts/{ids[item]}/record",
            json={
                "id": entry_id or str(uuid4()),
                "changes": [
                    {"exercise_id": ids["run"], "set": n, "duration_seconds": s}
                    for n, s in times.items()
                ],
            },
        )
    )


def _faster(ids: dict) -> dict:
    """The offer the stub makes: next Tempo's reps at 7:30–7:40/mi."""
    return {
        "title": "Next Tempo",
        "writes": [
            {
                "tool": "revise_planned_workout",
                "arguments": {
                    "plan_item_id": ids["next"],
                    "exercises": [
                        {"exercise_id": ids["run"], "sets": _tempo_sets(450, 460)}
                    ],
                },
            }
        ],
    }


async def _rep_paces(ada, plan_item_id: str) -> list[tuple[int, int] | None]:
    """Each segment's pace range, in whole seconds per mile."""
    item = await _ok(await ada.koach.get(f"/api/plan-items/{plan_item_id}"))
    return [
        None
        if s["pace_min_s_per_km"] is None
        else (
            round(Decimal(s["pace_min_s_per_km"]) * MILE),
            round(Decimal(s["pace_max_s_per_km"]) * MILE),
        )
        for e in item["workout"]["exercises"]
        for s in e["sets"]
    ]


ON_PACE = {2: 457, 4: 462, 6: 460, 8: 455}  # 7:37, 7:42, 7:40, 7:35


async def test_a_tempo_on_pace_offers_faster_paces_on_the_next_tempo_only(
    browsers, suggestion_model, owner_engine
):
    ada, user_id = await _signed_in(browsers)
    ids = await _week(ada)
    # The rule on the template's Run exercise, as "Tempo mile" would be.
    await _rule(ada, {"workout_exercise_id": ids["tempo_exercise"]})
    entry_id = str(uuid4())
    suggestion_model(
        scripted_model(
            ToolCallPart("read_rules_for_session", {"entry_id": entry_id}),
            ToolCallPart("offer_changes", _faster(ids)),
            "Every rep was on pace (7:37, 7:42, 7:40, 7:35 in 7:35–7:45).",
        )
    )

    await _record(ada, ids, "first", ON_PACE, entry_id)
    [run] = await _ended(owner_engine, user_id)

    assert (run["status"], str(run["training_session_id"])) == ("done", entry_id)
    shown = await all_turns(ada.koach)
    [suggested] = [t for t in shown if t["kind"] == "suggestion"]
    offer = suggested["offer"]
    assert [w["line"] for w in offer["lines"]] == [
        f"Change “Tempo” on Mon 14 Dec{_YEAR_2026}:"
        " “Run” 4 reps 7:35–7:45 → 7:30–7:40/mi"
    ]
    before = {k: await _rep_paces(ada, ids[k]) for k in ("first", "easy", "next")}

    applied = await ada.koach.post(f"/api/offers/{offer['id']}/apply")
    assert applied.status_code == 200, applied.text

    after = {k: await _rep_paces(ada, ids[k]) for k in ("first", "easy", "next")}
    # 7:30–7:40 round-trips exactly through seconds per km.
    assert after["next"] == [(450, 460) if n in REPS else None for n in range(1, 10)]
    assert before["next"] == [(455, 465) if n in REPS else None for n in range(1, 10)]
    assert after["first"] == before["first"] and after["easy"] == before["easy"]


async def test_a_slow_rep_still_queues_once_however_often_it_is_recorded(
    browsers, suggestion_model, owner_engine
):
    ada, user_id = await _signed_in(browsers)
    ids = await _week(ada)
    await _rule(ada, {"activity_type": "run"})
    suggestion_model(scripted_model("Rep 2 ran 7:52 against 7:45, so the paces hold."))
    entry_id = str(uuid4())

    for _ in range(2):  # the same create, repeated
        await _record(ada, ids, "first", ON_PACE | {4: 472}, entry_id)
    [run] = await _ended(owner_engine, user_id)

    assert run["status"] == "done"
    [turn] = await _suggestion_turns(owner_engine, user_id)
    # It offered nothing, so its Turn is hidden.
    assert turn["hidden"] is True


@pytest.mark.parametrize(
    "case", ["unknown_time", "rep_left_out", "no_paces", "no_rule"]
)
async def test_a_run_that_cannot_progress_queues_nothing(
    browsers, suggestion_model, owner_engine, case
):
    ada, user_id = await _signed_in(browsers)
    ids = await _week(ada)
    suggestion_model(scripted_model())
    if case != "no_rule":
        await _rule(ada, {"activity_type": "run"})

    if case == "unknown_time":
        # Did it as planned: each rep's time is unknown, never on pace.
        recorded = await _record(ada, ids, "first", {})
    elif case == "rep_left_out":
        # Three reps timed and on pace, the fourth not run: its pace is unknown.
        recorded = await _ok(
            await ada.koach.post(
                f"/api/planned-workouts/{ids['first']}/record",
                json={
                    "id": str(uuid4()),
                    "changes": [
                        {"exercise_id": ids["run"], "set": n, "duration_seconds": t}
                        for n, t in ON_PACE.items()
                        if n != 8
                    ]
                    + [{"exercise_id": ids["run"], "set": 8, "remove": True}],
                },
            )
        )
    elif case == "no_paces":
        # The easy run plans no pace, however it was timed.
        recorded = await _record(ada, ids, "easy", {1: 2_100})
    else:
        recorded = await _record(ada, ids, "first", ON_PACE)

    assert recorded["plan_item"]["outcome"] is not None
    assert await _runs(owner_engine, user_id) == []
    # Only one rep untimed is still unknown pace: nothing.
    if case == "unknown_time":
        partly = dict(ON_PACE)
        del partly[6]
        await _record(ada, ids, "next", partly)
        assert await _runs(owner_engine, user_id) == []


async def test_a_run_whose_rule_is_removed_while_it_waits_is_skipped(
    browsers, suggestion_model, owner_engine, sessions, gate
):
    ada, user_id = await _signed_in(browsers)
    ids = await _week(ada)
    await _rule(ada, {"activity_type": "run"})
    suggestion_model(scripted_model(ToolCallPart("wait_here", {}), "Noted."))
    started = await conversation.start_reply(
        sessions,
        Actor(user_id=user_id, source="person", interface="web"),
        uuid4(),
        "Hold on.",
    )

    async def reached() -> bool:
        return gate.reached == 1

    await _wait_until(reached, "the reply to reach the gate")
    # Queued while the reply runs, so it waits; then its rule is removed.
    await _record(ada, ids, "first", ON_PACE)

    async def kicked() -> bool:
        return not suggestion_runs.starting()

    await _wait_until(kicked, "the record's start to finish")
    assert [r["status"] for r in await _runs(owner_engine, user_id)] == ["waiting"]
    [rule] = (await _ok(await ada.koach.get("/api/progression-rules")))["rules"]
    removed = await ada.koach.delete(f"/api/progression-rules/{rule['id']}")
    assert removed.status_code in (200, 204), removed.text
    gate.open.set()
    assert isinstance(started, conversation.StartedReply)
    assert started.reply.task is not None
    await started.reply.task

    [run] = await _ended(owner_engine, user_id)
    assert (run["status"], run["skipped_reason"], run["turn_id"]) == (
        "skipped",
        "no_sets",
        None,
    )
    assert await _suggestion_turns(owner_engine, user_id) == []


# ---- Mile splits ---------------------------------------------------------------
# "Steady" is one rep, 5 mi @ 8:45–9:15/mi, so its mile splits judge its pace.

ONE_MILE = {"value": "1", "unit": "mi"}


async def _steady(ada) -> dict:
    await _ok(await ada.koach.patch("/api/profile", json={"units": "us"}))
    run = (await _library(ada))["Run"]["id"]
    steady = await _ok(
        await ada.koach.post(
            "/api/templates",
            json={
                "id": str(uuid4()),
                "name": "Steady",
                "activity_type": "run",
                "exercises": [
                    {
                        "exercise_id": run,
                        "sets": [
                            {
                                "distance": {"value": "5", "unit": "mi"},
                                "pace": _pace(525, 555),
                                "label": "rep",
                            }
                        ],
                    }
                ],
            },
        )
    )
    item = await _ok(
        await ada.koach.post(
            "/api/planned-workouts",
            json={
                "id": str(uuid4()),
                "local_date": MONDAY,
                "template_id": steady["id"],
            },
        )
    )
    return {"run": run, "item": item["id"]}


def _miles(*seconds: int) -> list[dict]:
    return [{"duration_seconds": s, "distance": ONE_MILE} for s in seconds]


async def test_a_steady_runs_slow_mile_misses_its_pace_and_its_splits_progress_it(
    browsers, suggestion_model, owner_engine
):
    ada, user_id = await _signed_in(browsers)
    ids = await _steady(ada)
    await _rule(ada, {"activity_type": "run"})
    suggestion_model(scripted_model("Mile 4 ran 9:20 against 9:15, so the paces hold."))

    # The average is 9:00, inside the range; mile 4 at 9:20 is not.
    recorded = await _ok(
        await ada.koach.post(
            f"/api/planned-workouts/{ids['item']}/record",
            json={"id": str(uuid4()), "splits": _miles(530, 530, 540, 560, 540)},
        )
    )

    assert recorded["suggested_outcome"] == "partly_done"
    [miss] = recorded["misses"]
    assert (miss["kind"], miss["split"]) == ("pace", 4)
    assert round(Decimal(miss["actual"]) * MILE) == 560
    session = recorded["session"]
    # The session's time and distance are the splits' sums, exactly 5 mi.
    assert session["duration_seconds"] == 2700
    assert Decimal(session["distance_m"]) == Decimal("8046.72")
    read = await _ok(await ada.koach.get(f"/api/training-sessions/{session['id']}"))
    assert [s["duration_seconds"] for s in read["splits"]] == [530, 530, 540, 560, 540]
    # Splits make the rep's pace known though its own time was never given.
    [run] = await _ended(owner_engine, user_id)
    assert (run["status"], str(run["training_session_id"])) == ("done", session["id"])


async def test_a_steady_run_without_splits_or_time_queues_nothing(
    browsers, suggestion_model, owner_engine
):
    ada, user_id = await _signed_in(browsers)
    ids = await _steady(ada)
    await _rule(ada, {"activity_type": "run"})
    suggestion_model(scripted_model())
    recorded = await _ok(
        await ada.koach.post(
            f"/api/planned-workouts/{ids['item']}/record", json={"id": str(uuid4())}
        )
    )
    assert recorded["suggested_outcome"] == "done"
    assert recorded["session"]["splits"] == []
    assert await _runs(owner_engine, user_id) == []


async def test_an_agent_records_reads_and_clears_a_runs_splits(
    browsers, sessions, owner_engine
):
    ada, user_id = await _signed_in(browsers)
    agent = _agent(user_id)
    turn = await _turn(sessions, user_id)
    last = {"duration_seconds": 96, "distance": {"value": "0.2", "unit": "mi"}}
    arguments = {
        "local_date": THURSDAY,
        "activity_type": "run",
        "fulfils": None,
        "splits": [*_miles(480, 475), last],
    }
    recorded = await call_tool(
        sessions, agent, turn, 0, "record_training_session", arguments
    )
    assert recorded.status == "done", recorded.result
    entry_id = recorded.entry_id
    read = await call_tool(
        sessions, agent, turn, 1, "read_training_session", {"entry_id": str(entry_id)}
    )
    splits = read.reply["splits"]
    assert [s["duration_seconds"] for s in splits] == [480, 475, 96]
    assert Decimal(splits[2]["distance_m"]) == Decimal("321.8688")
    assert read.reply["duration_seconds"] == 1051

    cleared = await call_tool(
        sessions,
        agent,
        turn,
        2,
        "edit_training_session",
        {"entry_id": str(entry_id), "splits": []},
    )
    assert cleared.status == "done", cleared.result
    out = await _ok(await ada.koach.get(f"/api/training-sessions/{entry_id}"))
    # The splits go; the time they summed to stays as recorded.
    assert out["splits"] == [] and out["duration_seconds"] == 1051

    refused = await ada.koach.post(
        "/api/training-sessions",
        json={
            "id": str(uuid4()),
            "local_date": THURSDAY,
            "activity_type": "strength",
            "splits": _miles(480),
        },
    )
    assert refused.status_code == 422
    assert refused.json()["error"]["details"][0]["field"] == "splits"

    # A run with splits can't turn strength while it keeps them.
    again = await call_tool(
        sessions,
        agent,
        turn,
        3,
        "edit_training_session",
        {"entry_id": str(entry_id), "splits": _miles(480)},
    )
    assert again.status == "done", again.result
    turned = await ada.koach.patch(
        f"/api/training-sessions/{entry_id}", json={"activity_type": "strength"}
    )
    assert turned.status_code == 422
    # Deleting the run deletes its splits with it.
    deleted = await ada.koach.delete(f"/api/entries/{entry_id}")
    assert deleted.status_code in (200, 204), deleted.text
    async with owner_engine.connect() as connection:
        live = await connection.scalar(
            text(
                "SELECT count(*) FROM run_splits"
                " WHERE session_id = :s AND deleted_at IS NULL"
            ),
            {"s": entry_id},
        )
    assert live == 0


async def test_an_added_warm_up_mile_is_not_judged_as_the_steady_rep(
    browsers, suggestion_model, owner_engine
):
    ada, _ = await _signed_in(browsers)
    ids = await _steady(ada)
    suggestion_model(scripted_model())
    warm = {"duration_seconds": 630, "distance": ONE_MILE, "set_type": "warm_up"}
    recorded = await _ok(
        await ada.koach.post(
            f"/api/planned-workouts/{ids['item']}/record",
            json={
                "id": str(uuid4()),
                "changes": [
                    {"exercise_id": ids["run"], "set": 1, "duration_seconds": 2700},
                    {"exercise_id": ids["run"], **warm},
                ],
                # Mile 1 is the 10:30 warm-up the plan didn't have.
                "splits": _miles(630, 540, 540, 540, 540, 540),
            },
        )
    )
    assert recorded["suggested_outcome"] == "done", recorded["misses"]
