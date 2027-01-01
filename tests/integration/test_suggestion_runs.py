"""Suggestion runs and progression suggestions (T51, TDD R2 7, ADR 0010).

Signs in through the real Keycloak and drives Koach with scripted stub replies
(T05), never a real model. "Upper A" (bench press, barbell row) is planned on
Mon 7 Dec and Mon 14 Dec 2026 by a two-week program; the session on 7 Dec
fulfils the first, so Q9's default changes the second. Rules, lines and
expected values are written by hand. Waits are polls, never fixed sleeps. All
data is synthetic.
"""

import asyncio
from collections.abc import AsyncIterator
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

import pytest
from pydantic_ai.messages import ToolCallPart
from pydantic_ai.models.function import FunctionModel
from sqlalchemy import text

from koach.services import conversation, suggestion_runs
from koach.services.models_stub import scripted_model
from koach.services.tools import call_tool
from koach.services.unit_of_work import Actor, unit_of_work
from tests.integration import test_auth, test_conversation
from tests.integration.conftest import suggestions_settled
from tests.integration.conversations import all_turns, koach_conversation
from tests.integration.test_templates import _create, _five, _ok
from tests.integration.test_training import _library, _signed_in

_scalar = test_auth._scalar
_sign_in_settings = test_auth._sign_in_settings
app = test_auth.app
browsers = test_auth.browsers
sessions = test_auth.sessions
# Koach's test catalog and gate (tests/integration/test_conversation.py).
catalog = test_conversation.catalog
gate = test_conversation.gate
_wait_until = test_conversation._wait_until

pytestmark = pytest.mark.anyio

# A line names a day outside the current year with its year.
_YEAR_2026 = "" if date.today().year == 2026 else " 2026"

RULE = "add 5 lb when every working set hits its reps"
MONDAY = "2026-12-07"
NEXT_MONDAY = "2026-12-14"
REPLY = f'Following your rule "{RULE}": Upper A next Monday goes up 5 lb.'


@pytest.fixture(autouse=True)
async def _nothing_left_running() -> AsyncIterator[None]:
    yield
    await conversation.shutdown_replies()
    assert not conversation.running()


@pytest.fixture
def suggestion_model(monkeypatch, catalog):
    """Script Koach's next model requests, and note each request's tool names."""
    monkeypatch.setattr(conversation, "CATALOG", catalog)
    chosen: dict[str, Any] = {}
    monkeypatch.setattr(conversation, "_resolve", lambda key: chosen["model"])

    def use(model: FunctionModel) -> list[set[str]]:
        tools: list[set[str]] = []
        respond, stream = model.function, model.stream_function
        assert respond is not None and stream is not None

        def noting(messages, info):
            tools.append({t.name for t in info.function_tools})
            return respond(messages, info)

        async def streaming(messages, info):
            tools.append({t.name for t in info.function_tools})
            async for part in stream(messages, info):
                yield part

        chosen["model"] = FunctionModel(noting, stream_function=streaming)
        return tools

    return use


# --- helpers ------------------------------------------------------------------


def _agent(user_id: UUID) -> Actor:
    return Actor(user_id=user_id, source="agent", interface="agent", agent_id="koach")


async def _runs(engine, user_id: UUID) -> list[dict]:
    async with engine.connect() as connection:
        rows = await connection.execute(
            text(
                "SELECT id, training_session_id, turn_id, status, skipped_reason"
                " FROM suggestion_runs WHERE user_id = :u ORDER BY created_at"
            ),
            {"u": user_id},
        )
        return [dict(r._mapping) for r in rows]


async def _suggestion_turns(engine, user_id: UUID) -> list[dict]:
    async with engine.connect() as connection:
        rows = await connection.execute(
            text(
                "SELECT id, reply_to, agent_id, text, status, hidden FROM turns"
                " WHERE user_id = :u AND kind = 'suggestion' ORDER BY started_at"
            ),
            {"u": user_id},
        )
        return [dict(r._mapping) for r in rows]


async def _ended(engine, user_id: UUID, count: int = 1) -> list[dict]:
    """Poll until `count` runs exist and none is waiting or running."""
    found: list[dict] = []

    async def settled() -> bool:
        nonlocal found
        found = await _runs(engine, user_id)
        return len(found) >= count and all(
            r["status"] not in ("waiting", "running") for r in found
        )

    await _wait_until(settled, "the suggestion runs to end")
    return found


async def _block(browser) -> dict:
    """Upper A on Mon 7 and Mon 14 Dec, from a two-week program, and the rule."""
    library = await _library(browser)
    bench, row = library["Bench press"]["id"], library["Barbell row"]["id"]
    upper = await _ok(
        await _create(browser, name="Upper A", exercises=[_five(bench), _five(row)])
    )
    program = await _ok(
        await browser.koach.post(
            "/api/programs",
            json={
                "id": str(uuid4()),
                "name": "Strength block",
                "weeks": 2,
                "slots": [
                    {"week": week, "weekday": 1, "template_id": upper["id"]}
                    for week in (1, 2)
                ],
            },
        )
    )
    preview = await _ok(
        await browser.koach.get(
            f"/api/programs/{program['id']}/start-preview",
            params={"starts_on": MONDAY},
        )
    )
    started = await _ok(
        await browser.koach.post(
            "/api/program-runs",
            json={
                "id": str(uuid4()),
                "program_id": program["id"],
                "starts_on": MONDAY,
                "slots": preview["basis"],
            },
        )
    )
    planned = {p["local_date"]: p["id"] for p in started["planned"]}
    await _ok(
        await browser.koach.put(
            "/api/progression-rules",
            json={
                "id": str(uuid4()),
                "scope": {"activity_type": "strength"},
                "text": RULE,
            },
        )
    )
    return {
        "bench": bench,
        "row": row,
        "first": planned[MONDAY],
        "next": planned[NEXT_MONDAY],
    }


def _sets(ids: dict, reps: int | None = 5) -> list[dict]:
    return [
        {"exercise_id": e, "set_type": "working", "reps": reps}
        for e in (ids["bench"], ids["row"])
    ]


async def _record(browser, ids: dict, session_id: str | None = None, **body) -> str:
    recorded = await _ok(
        await browser.koach.post(
            "/api/training-sessions",
            json={
                "id": session_id or str(uuid4()),
                "local_date": MONDAY,
                "activity_type": "strength",
                "sets": _sets(ids),
            }
            | body,
        )
    )
    return recorded["id"]


def _heavier(ids: dict) -> dict:
    """The offer Koach scripts: Upper A on 14 Dec, 5 lb heavier."""
    return {
        "title": "Next Upper A",
        "writes": [
            {
                "tool": "revise_planned_workout",
                "arguments": {
                    "plan_item_id": ids["next"],
                    "exercises": [
                        {
                            "exercise_id": e,
                            "sets": [
                                {
                                    "reps_min": 5,
                                    "reps_max": 5,
                                    "load": {"value": "140", "unit": "lb"},
                                }
                            ]
                            * 3,
                        }
                        for e in (ids["bench"], ids["row"])
                    ],
                },
            }
        ],
    }


async def _suggestion_turn(sessions, user_id: UUID, **columns) -> UUID:
    """A hand-made suggestion Turn, as the runner starts one."""
    turn = uuid4()
    values = {"status": "done"} | columns
    assignments = ", ".join(f":{k}" for k in values)
    async with unit_of_work(_agent(user_id), sessions) as session:
        await session.execute(
            text(
                "INSERT INTO turns (id, user_id, conversation_id,"
                " author, agent_id, kind, "
                f"{', '.join(values)}) VALUES (:t, :u, :conversation, 'agent', 'koach',"
                f" 'suggestion', {assignments})"
            ),
            {
                "t": turn,
                "u": user_id,
                "conversation": await koach_conversation(session, user_id),
                **values,
            },
        )
    return turn


# --- the suggestion -----------------------------------------------------------


async def test_a_qualifying_session_starts_one_suggestion_that_offers_the_next_workout(
    browsers, suggestion_model, owner_engine
):
    ada, user_id = await _signed_in(browsers)
    ids = await _block(ada)
    # The script needs the session's ID, so it is chosen first.
    session_id = str(uuid4())
    tools = suggestion_model(
        scripted_model(
            ToolCallPart("read_rules_for_session", {"entry_id": session_id}),
            ToolCallPart("offer_changes", _heavier(ids)),
            REPLY,
        )
    )

    await _record(ada, ids, session_id, fulfils=ids["first"])
    [run] = await _ended(owner_engine, user_id)

    assert run["status"] == "done" and run["skipped_reason"] is None
    assert str(run["training_session_id"]) == session_id
    [turn] = await _suggestion_turns(owner_engine, user_id)
    assert turn == {
        "id": run["turn_id"],
        "reply_to": None,
        "agent_id": "koach",
        "text": REPLY,
        "status": "done",
        "hidden": False,
    }
    shown = await all_turns(ada.koach)
    [suggested] = [t for t in shown if t["kind"] == "suggestion"]
    assert suggested["id"] == str(run["turn_id"])
    assert suggested["text"] == REPLY
    offer = suggested["offer"]
    assert offer["status"] == "open"
    assert offer["title"] == "Next Upper A"
    # It opened a conversation of its own, titled with its offer, with a dot
    # and the open offer on its row until the person opens it (T81).
    listed = (await ada.koach.get("/api/conversations")).json()
    [own] = [c for c in listed["conversations"] if c["started_by"] == "suggestion_run"]
    assert (own["title"], own["unread"], own["open_offers"]) == (
        "Next Upper A",
        True,
        1,
    )
    assert offer["conversation_id"] == own["id"]
    read = (await ada.koach.get(f"/api/conversations/{own['id']}")).json()
    assert [t["id"] for t in read["turns"]] == [str(run["turn_id"])]
    seen = await ada.koach.patch(f"/api/conversations/{own['id']}", json={"seen": True})
    assert seen.json()["unread"] is False
    # The person's own reply there, and Koach's answer to it, bring no dot back.
    suggestion_model(scripted_model("Sounds good."))
    replied = await ada.koach.post(
        "/api/conversation/turns",
        json={"id": str(uuid4()), "text": "Why 140?", "conversation_id": own["id"]},
    )
    assert replied.status_code == 200, replied.text
    listed = (await ada.koach.get("/api/conversations")).json()
    [own] = [c for c in listed["conversations"] if c["id"] == own["id"]]
    assert own["unread"] is False
    assert [(w["line"], w["noun"]) for w in offer["lines"]] == [
        (
            f"Change “Upper A” on Mon 14 Dec{_YEAR_2026}:"
            " “Bench press” 1×5 warm-up, 3×5 @ 135 lb → 3×5 @ 140 lb;"
            " “Barbell row” 1×5 warm-up, 3×5 @ 135 lb → 3×5 @ 140 lb",
            "workout",
        )
    ]

    applied = await ada.koach.post(f"/api/offers/{offer['id']}/apply")
    assert applied.status_code == 200, applied.text
    assert applied.json()["offer"]["status"] == "applied"
    # The PRD's exit step: next Monday's Upper A is 140 lb, the one done keeps 135.
    # 135 lb is 61.2 kg and 140 lb is 63.5 kg.
    loads = {}
    for day, key in ((MONDAY, "first"), (NEXT_MONDAY, "next")):
        item = await _ok(await ada.koach.get(f"/api/plan-items/{ids[key]}"))
        loads[day] = {
            round(Decimal(s["load_kg"]), 1)
            for e in item["workout"]["exercises"]
            for s in e["sets"]
            if s["set_type"] == "working"
        }
    assert loads == {MONDAY: {Decimal("61.2")}, NEXT_MONDAY: {Decimal("63.5")}}

    # The suggestion agent's writes are offer_changes and the plan writes it
    # drafts, on every request.
    drafts = {"offer_changes", *conversation.SUGGESTION_DRAFTS}
    assert tools and all(seen - _reads() == drafts for seen in tools)


def _reads() -> set[str]:
    return {name for name, tool in conversation.CATALOG.items() if not tool.writes}


async def _held(sessions, user_id: UUID) -> UUID:
    """A reply Turn left running, holding the one-running-reply index."""
    turn = uuid4()
    async with unit_of_work(_agent(user_id), sessions) as session:
        await session.execute(
            text(
                "INSERT INTO turns (id, user_id, conversation_id,"
                " author, agent_id, status)"
                " VALUES (:t, :u, :conversation, 'agent', 'koach', 'running')"
            ),
            {
                "conversation": await koach_conversation(session, user_id),
                "t": turn,
                "u": user_id,
            },
        )
    return turn


async def _release(sessions, user_id: UUID, turn: UUID) -> None:
    async with unit_of_work(_agent(user_id), sessions) as session:
        await session.execute(
            text("UPDATE turns SET status = 'done' WHERE id = :t"), {"t": turn}
        )


async def _waiting_behind_a_reply(browser, sessions, owner_engine, user_id, ids):
    """A session's run left waiting by a running reply, which then ends."""
    held = await _held(sessions, user_id)
    session_id = await _record(browser, ids)
    await _record(browser, ids, session_id)  # the same create, repeated
    edited = await browser.koach.patch(
        f"/api/training-sessions/{session_id}", json={"sets": _sets(ids, reps=6)}
    )
    assert edited.status_code == 200, edited.text
    await suggestions_settled()
    assert [r["status"] for r in await _runs(owner_engine, user_id)] == ["waiting"]
    await _release(sessions, user_id, held)


async def test_saving_the_session_again_or_claiming_it_at_once_starts_one_run(
    browsers, suggestion_model, owner_engine, sessions
):
    ada, user_id = await _signed_in(browsers)
    ids = await _block(ada)
    suggestion_model(scripted_model("No change is due yet."))
    await _waiting_behind_a_reply(ada, sessions, owner_engine, user_id, ids)

    # Three triggers at once, as two processes and a retried kick would.
    started = await asyncio.gather(
        *(suggestion_runs.start_waiting(sessions, user_id) for _ in range(3))
    )

    assert len([t for t in started if t is not None]) == 1
    [run] = await _ended(owner_engine, user_id)
    assert run["status"] == "done"
    assert len(await _suggestion_turns(owner_engine, user_id)) == 1


async def test_at_startup_a_waiting_run_starts(
    browsers, suggestion_model, owner_engine, sessions
):
    ada, user_id = await _signed_in(browsers)
    ids = await _block(ada)
    suggestion_model(scripted_model("No change is due yet."))
    await _waiting_behind_a_reply(ada, sessions, owner_engine, user_id, ids)

    suggestion_runs.kick_all(sessions)

    [run] = await _ended(owner_engine, user_id)
    assert run["status"] == "done"


async def test_a_run_that_decides_nothing_is_due_leaves_a_hidden_turn(
    browsers, suggestion_model, owner_engine
):
    ada, user_id = await _signed_in(browsers)
    ids = await _block(ada)
    session_id = str(uuid4())
    suggestion_model(
        scripted_model(
            ToolCallPart("read_rules_for_session", {"entry_id": session_id}),
            "No change is due yet.",
        )
    )

    await _record(ada, ids, session_id)
    [run] = await _ended(owner_engine, user_id)

    assert run["status"] == "done"
    [turn] = await _suggestion_turns(owner_engine, user_id)
    assert turn["hidden"] is True and turn["status"] == "done"
    shown = await all_turns(ada.koach)
    assert shown == []
    # Its tool calls stay stored.
    assert (
        await _scalar(
            owner_engine,
            "SELECT tool FROM tool_calls WHERE turn_id = :t",
            t=turn["id"],
        )
        == "read_rules_for_session"
    )


# --- waiting and skipping -----------------------------------------------------


async def test_a_run_waits_while_the_persons_reply_runs_and_starts_when_it_ends(
    browsers,
    suggestion_model,
    owner_engine,
    sessions,
    gate,
):
    ada, user_id = await _signed_in(browsers)
    ids = await _block(ada)
    suggestion_model(
        scripted_model(
            ToolCallPart("wait_here", {}),
            "Noted.",
            "No change is due yet.",
        )
    )
    started = await conversation.start_reply(
        sessions,
        Actor(user_id=user_id, source="person", interface="web"),
        uuid4(),
        "Hold on.",
    )

    async def reached() -> bool:
        return gate.reached == 1

    await _wait_until(reached, "the reply to reach the gate")
    await _record(ada, ids)

    async def waiting() -> bool:
        runs = await _runs(owner_engine, user_id)
        return [r["status"] for r in runs] == ["waiting"]

    await _wait_until(waiting, "the run to be waiting")
    assert await _suggestion_turns(owner_engine, user_id) == []
    gate.open.set()
    assert isinstance(started, conversation.StartedReply)
    assert started.reply.task is not None
    await started.reply.task

    [run] = await _ended(owner_engine, user_id)
    assert run["status"] == "done"
    [turn] = await _suggestion_turns(owner_engine, user_id)
    assert turn["id"] == run["turn_id"]


@pytest.mark.parametrize("reason", ["no_sets", "off_day", "read_only", "deleted"])
async def test_a_run_that_may_not_run_ends_skipped_with_its_reason_and_no_turn(
    browsers,
    suggestion_model,
    owner_engine,
    sessions,
    gate,
    reason,
):
    ada, user_id = await _signed_in(browsers)
    ids = await _block(ada)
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
    # Recorded while the reply runs, so the run waits; then it stops qualifying.
    session_id = await _record(ada, ids, local_date="2026-12-08")

    async def kicked() -> bool:
        return not suggestion_runs.starting()

    # The record's own start finds the reply running and leaves the run waiting.
    await _wait_until(kicked, "the record's start to finish")
    assert [r["status"] for r in await _runs(owner_engine, user_id)] == ["waiting"]
    if reason == "no_sets":
        changed = await ada.koach.patch(
            f"/api/training-sessions/{session_id}", json={"sets": _sets(ids, None)}
        )
    elif reason == "off_day":
        changed = await ada.koach.put("/api/off-days/2026-12-08", json={})
    elif reason == "read_only":
        changed = await ada.koach.put(
            "/api/agent-mode", json={"agent_mode": "read_only"}
        )
    else:
        changed = await ada.koach.delete(f"/api/entries/{session_id}")
    assert changed.status_code in (200, 204), changed.text
    gate.open.set()
    assert isinstance(started, conversation.StartedReply)
    assert started.reply.task is not None
    await started.reply.task

    [run] = await _ended(owner_engine, user_id)
    assert (run["status"], run["skipped_reason"], run["turn_id"]) == (
        "skipped",
        reason,
        None,
    )
    assert await _suggestion_turns(owner_engine, user_id) == []


async def test_without_a_model_key_a_run_ends_skipped(
    browsers, monkeypatch, owner_engine
):
    ada, user_id = await _signed_in(browsers)
    ids = await _block(ada)

    def no_key(key):
        raise conversation.ModelKeyMissingError()

    monkeypatch.setattr(conversation, "_resolve", no_key)
    await _record(ada, ids)

    [run] = await _ended(owner_engine, user_id)
    assert (run["status"], run["skipped_reason"]) == ("skipped", "no_model_key")
    assert await _suggestion_turns(owner_engine, user_id) == []


# --- what a suggestion may write ----------------------------------------------


async def test_a_suggestion_turn_drafts_every_write_and_refuses_one_on_an_off_day(
    browsers, sessions, owner_engine
):
    ada, user_id = await _signed_in(browsers)
    off = await ada.koach.put("/api/off-days/2026-12-09", json={})
    assert off.status_code == 200, off.text
    turn = await _suggestion_turn(sessions, user_id, status="running")

    # Apply directly, yet the write is drafted, not run.
    rest = await call_tool(
        sessions, _agent(user_id), turn, 0, "plan_rest", {"local_date": "2026-12-10"}
    )
    assert rest.status == "done", rest.result
    assert rest.reply["offered"] is True
    assert (
        await _scalar(
            owner_engine, "SELECT kind FROM offers WHERE id = :o", o=rest.offer_id
        )
        == "suggestion"
    )
    assert (
        await _scalar(
            owner_engine,
            "SELECT count(*) FROM plan_items WHERE user_id = :u",
            u=user_id,
        )
        == 0
    )

    walked = await call_tool(
        sessions,
        _agent(user_id),
        turn,
        1,
        "offer_changes",
        {
            "writes": [
                {
                    "tool": "record_training_session",
                    "arguments": {
                        "local_date": "2026-12-09",
                        "activity_type": "walk",
                        "fulfils": None,
                    },
                }
            ]
        },
    )
    assert (walked.status, walked.result) == (
        "failed",
        {"error": "off_day", "position": 1},
    )


async def test_a_run_killed_mid_turn_reads_failed_and_is_not_rerun(
    browsers, suggestion_model, owner_engine, sessions
):
    ada, user_id = await _signed_in(browsers)
    ids = await _block(ada)
    suggestion_model(scripted_model("No change is due yet."))
    # A run whose process died mid-Turn: still running, started long ago.
    lost_session = await _record(ada, ids, local_date="2026-12-01", fulfils=None)
    [first] = await _ended(owner_engine, user_id)
    long_ago = datetime.now(UTC) - conversation.STALE_AFTER - timedelta(minutes=1)
    async with owner_engine.begin() as connection:
        await connection.execute(
            text(
                "SELECT set_config('koach.user_id', :u, true),"
                " set_config('koach.source', 'agent', true),"
                " set_config('koach.agent_id', 'koach', true),"
                " set_config('koach.interface', 'agent', true)"
            ),
            {"u": str(user_id)},
        )
        await connection.execute(
            text(
                "UPDATE turns SET status = 'running', hidden = false,"
                " started_at = :at WHERE id = :t"
            ),
            {"at": long_ago, "t": first["turn_id"]},
        )
        await connection.execute(
            text("UPDATE suggestion_runs SET status = 'running' WHERE id = :r"),
            {"r": first["id"]},
        )

    shown = await all_turns(ada.koach)
    assert [(t["kind"], t["status"]) for t in shown] == [("suggestion", "failed")]

    # The next run starts; the lost one is marked failed and never runs again.
    suggestion_model(scripted_model("No change is due yet."))
    await _record(ada, ids)
    runs = await _ended(owner_engine, user_id, count=2)
    assert [(str(r["training_session_id"]), r["status"]) for r in runs][0] == (
        lost_session,
        "failed",
    )
    assert runs[1]["status"] == "done"
    assert len(await _suggestion_turns(owner_engine, user_id)) == 2
