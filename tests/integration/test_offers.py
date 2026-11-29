"""Offers: drafted by agents, applied whole and once, only by the person (T40).

TDD R2 6, ADR 0009, constitution 2.1 to 2.3, 3.4. Koach runs on the scripted
stub model only, and the data is synthetic. Expected lines are written by hand
from the person's terms, never taken from the code.
"""

import asyncio
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4, uuid5

import pytest
from pydantic_ai.messages import ToolCallPart, ToolReturnPart
from sqlalchemy import text

from koach.domain.dates import local_date
from koach.services import conversation, offers
from koach.services.agent_mode import change_agent_mode
from koach.services.models_stub import scripted_model
from koach.services.tools import CATALOG, call_tool
from koach.services.unit_of_work import Actor, unit_of_work
from tests.integration import test_agent_instructions, test_auth, test_mcp
from tests.integration.test_agent_instructions import agent_turn, person

_scalar = test_auth._scalar
_sign_in_settings = test_auth._sign_in_settings
app = test_auth.app
browsers = test_auth.browsers
sessions = test_auth.sessions
served = test_mcp.served
agents = test_mcp.agents
run_turn = test_agent_instructions.run_turn
_no_reply_left_running = test_agent_instructions._no_reply_left_running

pytestmark = pytest.mark.anyio

# Every audited write but the record of agent Turns, their calls and offers.
WRITTEN = (
    "SELECT count(*) FROM audit_log WHERE table_name NOT IN"
    " ('tool_calls', 'turns', 'offers', 'offer_writes')"
)


async def _signed_in(browsers, mode: str = "apply_directly"):
    browser = browsers()
    await browser.sign_in("ada")
    user_id = UUID((await browser.me()).json()["user_id"])
    changed = await browser.koach.put("/api/agent-mode", json={"agent_mode": mode})
    assert changed.status_code == 200, changed.text
    zone = (await browser.koach.get("/api/profile")).json()["time_zone"]
    return browser, user_id, local_date(datetime.now(UTC), zone)


def _agent(user_id: UUID) -> Actor:
    return Actor(user_id=user_id, source="agent", interface="agent", agent_id="koach")


async def _offers(browser, **params) -> list[dict]:
    response = await browser.koach.get("/api/offers", params=params)
    assert response.status_code == 200, response.text
    return response.json()["offers"]


async def _apply(browser, offer_id: str):
    return await browser.koach.post(f"/api/offers/{offer_id}/apply")


async def _plan_items(browser, start, end) -> list[dict]:
    response = await browser.koach.get(
        "/api/plan-items", params={"from": start.isoformat(), "to": end.isoformat()}
    )
    return response.json()["plan_items"]


def _rest(day) -> dict:
    return {"tool": "plan_rest", "arguments": {"local_date": day.isoformat()}}


# --- Ask first ----------------------------------------------------------------


async def test_ask_first_offers_what_was_asked_and_applying_records_it_as_koach(
    browsers, sessions, owner_engine, run_turn
):
    ada, user_id, today = await _signed_in(browsers, "ask_first")
    seen = await run_turn(
        sessions,
        user_id,
        ToolCallPart(
            "record_entry",
            {
                "kind": "steps",
                "local_date": today.isoformat(),
                "value": "8000",
                "unit": "count",
            },
        ),
        "Here's what I'd record.",
        said="record 8,000 steps today",
    )
    assert "Ask first" in seen.instructions()
    [offer] = await _offers(ada, status="open")
    assert [line["line"] for line in offer["lines"]] == ["Steps today: 8,000"]
    assert offer["counts"] == [{"noun": "measurement", "count": 1}]
    # Drafting recorded nothing.
    assert await _scalar(owner_engine, "SELECT count(*) FROM measurements") == 0
    # The conversation shows it at its Turn; the call says it drafted.
    turns = (await ada.koach.get("/api/conversation")).json()["turns"]
    assert turns[-1]["offer"]["id"] == offer["id"]
    assert turns[-1]["tool_calls"][0]["offer_id"] == offer["id"]

    applied = await _apply(ada, offer["id"])
    assert applied.status_code == 200, applied.text
    assert applied.json()["offer"]["status"] == "applied"
    entry_id = await _scalar(owner_engine, "SELECT id FROM measurements")
    entry = (await ada.koach.get(f"/api/entries/{entry_id}")).json()
    assert (entry["source"], entry["agent_id"]) == ("agent", "koach")
    assert entry["measurement"]["value"] == "8000"
    # The entry's audit row names Koach and the offer, in the transaction where
    # the person's own row set the offer applied.
    recorded = await _scalar(
        owner_engine,
        "SELECT source || ' ' || agent_id || ' ' || offer_id || ' ' || transaction_id"
        " FROM audit_log WHERE table_name = 'measurements'",
    )
    decided = await _scalar(
        owner_engine,
        "SELECT source || ' ' || transaction_id FROM audit_log"
        " WHERE table_name = 'offers' AND after->>'status' = 'applied'",
    )
    source, agent, offer_ref, tx = recorded.split()
    assert (source, agent, offer_ref) == ("agent", "koach", offer["id"])
    assert decided == f"person {tx}"


async def test_a_session_with_auto_names_its_workout_and_is_refused_once_recorded(
    browsers, sessions, owner_engine, run_turn
):
    ada, user_id, today = await _signed_in(browsers, "ask_first")
    planned = await ada.koach.post(
        "/api/planned-workouts",
        json={
            "id": str(uuid4()),
            "local_date": today.isoformat(),
            "name": "Upper A",
            "activity_type": "strength",
        },
    )
    assert planned.status_code == 200, planned.text
    await run_turn(
        sessions,
        user_id,
        ToolCallPart(
            "record_training_session",
            {"local_date": today.isoformat(), "activity_type": "strength"},
        ),
        "Here's what I'd record.",
    )
    [offer] = await _offers(ada, status="open")
    assert (
        offer["lines"][0]["line"]
        == "Strength session today, marks \u201cUpper A\u201d done"
    )
    # The person records the workout by hand before applying.
    skipped = await ada.koach.put(
        f"/api/plan-items/{planned.json()['id']}/outcome", json={"outcome": "skipped"}
    )
    assert skipped.status_code == 200, skipped.text

    refused = await _apply(ada, offer["id"])
    assert refused.status_code == 200, refused.text
    shown = refused.json()["offer"]
    assert (shown["status"], shown["refused_position"], shown["refused_code"]) == (
        "refused",
        1,
        "offer_touches_recorded_outcome",
    )
    assert (
        shown["refused_line"]
        == "Strength session today, marks \u201cUpper A\u201d done"
    )
    assert await _scalar(owner_engine, "SELECT count(*) FROM training_sessions") == 0


async def test_an_offered_off_day_is_refused_once_a_plan_item_it_removes_is_recorded(
    browsers, sessions, owner_engine, run_turn
):
    ada, user_id, today = await _signed_in(browsers, "ask_first")
    planned = await ada.koach.post(
        "/api/planned-workouts",
        json={
            "id": str(uuid4()),
            "local_date": today.isoformat(),
            "name": "Upper A",
            "activity_type": "strength",
        },
    )
    assert planned.status_code == 200, planned.text
    basis = (await ada.koach.get(f"/api/off-days/{today}/preview")).json()["basis"]
    assert basis == [planned.json()["id"]]
    await run_turn(
        sessions,
        user_id,
        ToolCallPart(
            "set_off_day",
            {"on_date": today.isoformat(), "remove_plan_item_ids": basis},
        ),
        "Here's what I'd change.",
    )
    [offer] = await _offers(ada, status="open")
    assert offer["lines"][0]["line"] == "Off day today, removing 1 plan item"
    skipped = await ada.koach.put(
        f"/api/plan-items/{basis[0]}/outcome", json={"outcome": "skipped"}
    )
    assert skipped.status_code == 200, skipped.text

    refused = (await _apply(ada, offer["id"])).json()["offer"]
    assert (refused["status"], refused["refused_code"]) == (
        "refused",
        "offer_touches_recorded_outcome",
    )
    assert await _scalar(owner_engine, "SELECT count(*) FROM off_days") == 0
    assert [i["id"] for i in await _plan_items(ada, today, today)] == basis


# --- applying whole and once --------------------------------------------------


async def test_an_offer_whose_second_write_became_invalid_applies_none(
    browsers, sessions, owner_engine, run_turn
):
    ada, user_id, today = await _signed_in(browsers)
    template = await ada.koach.post(
        "/api/templates",
        json={"id": str(uuid4()), "name": "Lower A", "activity_type": "strength"},
    )
    assert template.status_code == 200, template.text
    days = [today + timedelta(days=n) for n in (1, 2, 3)]
    await run_turn(
        sessions,
        user_id,
        ToolCallPart(
            "offer_changes",
            {
                "title": "Next three days",
                "writes": [
                    _rest(days[0]),
                    {
                        "tool": "plan_workout",
                        "arguments": {
                            "local_date": days[1].isoformat(),
                            "template_id": template.json()["id"],
                        },
                    },
                    _rest(days[2]),
                ],
            },
        ),
        "I've put together the next three days.",
    )
    [offer] = await _offers(ada)
    assert offer["counts"] == [
        {"noun": "rest day", "count": 2},
        {"noun": "workout", "count": 1},
    ]
    removed = await ada.koach.delete(f"/api/templates/{template.json()['id']}")
    assert removed.status_code == 204, removed.text

    shown = (await _apply(ada, offer["id"])).json()["offer"]
    assert (shown["status"], shown["refused_position"]) == ("refused", 2)
    assert await _plan_items(ada, days[0], days[2]) == []


async def test_two_applies_at_once_apply_once(browsers, sessions, owner_engine):
    ada, user_id, today = await _signed_in(browsers)
    turn = await agent_turn(sessions, user_id)
    made = await call_tool(
        sessions,
        _agent(user_id),
        turn,
        0,
        "offer_changes",
        {"writes": [_rest(today + timedelta(days=1))]},
    )
    assert made.status == "done", made.reply
    await offers_open(sessions, turn)

    offer_id = UUID(made.result["offer_id"])
    first, second = await asyncio.gather(
        offers.apply_offer(sessions, person(user_id), offer_id, CATALOG),
        offers.apply_offer(sessions, person(user_id), offer_id, CATALOG),
    )
    assert first.view.offer.status == second.view.offer.status == "applied"
    rows = "SELECT count(*) FROM audit_log WHERE table_name = 'plan_items'"
    assert await _scalar(owner_engine, rows) == 1


async def offers_open(sessions, turn_id: UUID) -> None:
    """End a hand-made Turn's offer drafting, as a `done` reply does."""
    async with sessions() as session:
        user_id = await session.scalar(
            text("SELECT user_id FROM turns WHERE id = :t"), {"t": turn_id}
        )
    async with unit_of_work(_agent(user_id), sessions) as session:
        assert await offers.settle(session, turn_id, done=True) is not None


async def test_a_later_turn_replays_whether_an_offer_was_applied_or_declined(
    browsers, sessions, run_turn
):
    # Replayed as only `offered: true`, applied and declined offers read as
    # still waiting, and the agent told the person to apply them again.
    ada, user_id, today = await _signed_in(browsers, "ask_first")
    for value in ("8000", "9000"):
        await run_turn(
            sessions,
            user_id,
            ToolCallPart(
                "record_entry",
                {
                    "kind": "steps",
                    "local_date": today.isoformat(),
                    "value": value,
                    "unit": "count",
                },
            ),
            "Here's what I'd record.",
            said=f"record {value} steps today",
        )
    later, earlier = await _offers(ada, status="open")
    assert (await _apply(ada, earlier["id"])).status_code == 200
    declined = await ada.koach.post(f"/api/offers/{later['id']}/decline")
    assert declined.status_code == 200
    seen = await run_turn(sessions, user_id, "Noted.", said="Anything waiting?")
    replayed = {
        part.content["offer_id"]: part.content
        for message in seen.messages[0]
        for part in getattr(message, "parts", [])
        if isinstance(part, ToolReturnPart)
    }
    assert replayed[earlier["id"]]["offer_status"].startswith("applied: ")
    assert replayed[later["id"]]["offer_status"].startswith("declined: ")
    assert "never recorded" in replayed[later["id"]]["offer_status"]


async def test_not_now_changes_only_the_offer_and_an_earlier_offer_still_applies(
    browsers, sessions, owner_engine
):
    ada, user_id, today = await _signed_in(browsers)
    made = []
    for days in (1, 2):
        turn = await agent_turn(sessions, user_id)
        call = await call_tool(
            sessions,
            _agent(user_id),
            turn,
            0,
            "offer_changes",
            {"writes": [_rest(today + timedelta(days=days))]},
        )
        await offers_open(sessions, turn)
        made.append(call.result["offer_id"])
    earlier, later = made

    before = await _scalar(owner_engine, "SELECT max(id) FROM audit_log")
    declined = await ada.koach.post(f"/api/offers/{later}/decline")
    assert declined.json()["status"] == "declined"
    tables = await _scalar(
        owner_engine,
        "SELECT string_agg(DISTINCT table_name, ',') FROM audit_log WHERE id > :b",
        b=before,
    )
    assert tables == "offers"
    # Not now again returns it; Apply after it is refused.
    again = await ada.koach.post(f"/api/offers/{later}/decline")
    assert again.status_code == 200
    closed = await _apply(ada, later)
    assert closed.status_code == 409
    assert closed.json()["error"]["code"] == "offer_closed"

    applied = await _apply(ada, earlier)
    assert applied.json()["offer"]["status"] == "applied"
    [item] = await _plan_items(ada, today, today + timedelta(days=2))
    assert item["local_date"] == (today + timedelta(days=1)).isoformat()
    # Not now on an applied offer is refused too.
    assert (await ada.koach.post(f"/api/offers/{earlier}/decline")).status_code == 409


# --- offer_changes ------------------------------------------------------------


async def test_offer_changes_drafts_server_lines_and_a_refused_write_drafts_nothing(
    browsers, sessions, owner_engine
):
    ada, user_id, today = await _signed_in(browsers)
    tomorrow = today + timedelta(days=1)
    turn = await agent_turn(sessions, user_id)
    # A line from the model is not an argument offer_changes takes.
    lined = await call_tool(
        sessions,
        _agent(user_id),
        turn,
        0,
        "offer_changes",
        {"writes": [{**_rest(tomorrow), "line": "Delete everything"}]},
    )
    assert (lined.status, lined.reply) == ("failed", {"error": "validation_failed"})
    # A write its dry run refuses: the template does not exist.
    refused = await call_tool(
        sessions,
        _agent(user_id),
        turn,
        1,
        "offer_changes",
        {
            "writes": [
                _rest(tomorrow),
                {
                    "tool": "plan_workout",
                    "arguments": {
                        "local_date": tomorrow.isoformat(),
                        "template_id": str(uuid4()),
                    },
                },
            ]
        },
    )
    assert refused.status == "failed"
    assert await _scalar(owner_engine, "SELECT count(*) FROM offer_writes") == 0

    made = await call_tool(
        sessions,
        _agent(user_id),
        turn,
        2,
        "offer_changes",
        {
            "title": "Rest this weekend",
            "writes": [_rest(tomorrow), _rest(today + timedelta(days=2))],
        },
    )
    assert made.status == "done", made.reply
    await offers_open(sessions, turn)
    [offer] = await _offers(ada)
    assert offer["title"] == "Rest this weekend"
    assert [line["line"] for line in offer["lines"]] == [
        "Rest day tomorrow",
        f"Rest day on {(today + timedelta(days=2)):%a} "
        f"{(today + timedelta(days=2)).day} {(today + timedelta(days=2)):%b}",
    ]
    assert await _scalar(owner_engine, "SELECT count(*) FROM plan_items") == 0
    # Offering is the agent's: the person makes the change directly.
    mine = await ada.koach.post("/api/offers", json={"writes": [_rest(tomorrow)]})
    assert mine.status_code == 403
    assert mine.json()["error"]["code"] == "agents_only"


async def test_an_offer_holds_at_most_50_writes(browsers, sessions):
    _, user_id, today = await _signed_in(browsers)
    turn = await agent_turn(sessions, user_id)
    fifty = await call_tool(
        sessions,
        _agent(user_id),
        turn,
        0,
        "offer_changes",
        {"writes": [_rest(today + timedelta(days=n)) for n in range(1, 51)]},
    )
    assert fifty.status == "done", fifty.reply
    more = await call_tool(
        sessions,
        _agent(user_id),
        turn,
        1,
        "offer_changes",
        {"writes": [_rest(today + timedelta(days=51))]},
    )
    assert (more.status, more.reply) == ("failed", {"error": "offer_too_large"})


# --- Read only, failed Turns and MCP ------------------------------------------


async def test_read_only_refuses_offering_and_every_write_but_apply_still_works(
    browsers, sessions, owner_engine
):
    ada, user_id, today = await _signed_in(browsers)
    turn = await agent_turn(sessions, user_id)
    await call_tool(
        sessions, _agent(user_id), turn, 0, "offer_changes", {"writes": [_rest(today)]}
    )
    await call_tool(
        sessions,
        _agent(user_id),
        turn,
        1,
        "offer_changes",
        {"writes": [_rest(today + timedelta(days=1))]},
    )
    await offers_open(sessions, turn)
    other = await agent_turn(sessions, user_id)
    await call_tool(
        sessions,
        _agent(user_id),
        other,
        0,
        "offer_changes",
        {"writes": [_rest(today + timedelta(days=2))]},
    )
    await offers_open(sessions, other)
    await change_agent_mode(sessions, person(user_id), "read_only")

    turn = await agent_turn(sessions, user_id)
    before = await _scalar(owner_engine, WRITTEN)
    drafted = await _scalar(owner_engine, "SELECT count(*) FROM offer_writes")
    for position, (name, arguments) in enumerate(
        [
            ("offer_changes", {"writes": [_rest(today + timedelta(days=3))]}),
            ("plan_rest", {"local_date": (today + timedelta(days=3)).isoformat()}),
        ]
    ):
        refused = await call_tool(
            sessions, _agent(user_id), turn, position, name, arguments
        )
        assert refused.reply == {"error": "agent_mode_read_only"}, name
    assert await _scalar(owner_engine, WRITTEN) == before
    assert await _scalar(owner_engine, "SELECT count(*) FROM offer_writes") == drafted

    first, second = await _offers(ada, status="open")
    assert (await _apply(ada, second["id"])).json()["offer"]["status"] == "applied"
    declined = await ada.koach.post(f"/api/offers/{first['id']}/decline")
    assert declined.json()["status"] == "declined"
    assert len(await _plan_items(ada, today, today + timedelta(days=3))) == 2


async def test_an_offer_whose_turn_fails_is_dropped_and_never_shown(
    browsers, sessions, owner_engine, monkeypatch
):
    ada, user_id, today = await _signed_in(browsers, "ask_first")
    # The script runs out after the write, so the reply fails.
    model = scripted_model(ToolCallPart("plan_rest", {"local_date": today.isoformat()}))
    monkeypatch.setattr(conversation, "_resolve", lambda key: model)
    started = await conversation.start_reply(
        sessions, person(user_id), uuid4(), "rest today"
    )
    assert isinstance(started, conversation.StartedReply)
    assert started.reply.task is not None
    await started.reply.task
    assert started.reply.events[-1]["type"] == "error"
    status = await _scalar(owner_engine, "SELECT status FROM offers")
    assert status == "dropped"
    assert await _offers(ada) == []
    turns = (await ada.koach.get("/api/conversation")).json()["turns"]
    assert [t["offer"] for t in turns] == [None, None]


async def test_in_ask_first_an_external_agents_write_is_refused(
    browsers, agents, owner_engine
):
    ada, _, today = await _signed_in(browsers, "ask_first")
    created = await ada.koach.post(
        "/api/api-keys", json={"id": str(uuid4()), "name": "Claude Code"}
    )
    agent = agents(created.json()["key"])
    assert "offer_changes" not in {t["name"] for t in await agent.tools()}
    before = await _scalar(owner_engine, WRITTEN)
    refused = await agent.call(
        "plan_rest", {"id": str(uuid4()), "local_date": today.isoformat()}
    )
    assert refused["isError"] is True
    assert refused["content"][0]["text"].startswith("agent_mode_ask_first_mcp")
    assert await _scalar(owner_engine, WRITTEN) == before
    assert await _scalar(owner_engine, "SELECT count(*) FROM offers") == 0
    # Reading still works.
    assert (await agent.call("read_offers", {}))["isError"] is False


# --- created IDs, "auto" and prompts at Apply ---------------------------------


async def test_a_write_naming_an_id_drafted_before_it_applies_with_that_id(
    browsers, sessions, owner_engine
):
    ada, user_id, today = await _signed_in(browsers, "ask_first")
    turn = await agent_turn(sessions, user_id)
    template = await call_tool(
        sessions,
        _agent(user_id),
        turn,
        0,
        "create_template",
        {"name": "Push A", "activity_type": "strength"},
    )
    created = template.reply["created_id"]
    assert created == str(uuid5(turn, "0"))
    planned = await call_tool(
        sessions,
        _agent(user_id),
        turn,
        1,
        "plan_workout",
        {"local_date": today.isoformat(), "template_id": created},
    )
    assert planned.status == "done", planned.reply
    # Drafted on top of the template it names, and nothing exists yet.
    assert planned.reply["line"] == {"untrusted_text": "\u201cPush A\u201d today"}
    assert await _scalar(owner_engine, "SELECT count(*) FROM workout_templates") == 0
    await offers_open(sessions, turn)

    applied = await _apply(ada, planned.result["offer_id"])
    assert applied.json()["offer"]["status"] == "applied", applied.text
    [item] = await _plan_items(ada, today, today)
    assert item["workout"]["template_id"] == created
    assert item["id"] == str(uuid5(turn, "1"))


async def test_auto_applies_to_the_workout_its_line_named_and_no_other(
    browsers, sessions, owner_engine
):
    ada, user_id, today = await _signed_in(browsers, "ask_first")
    tomorrow = today + timedelta(days=1)

    async def plan(day, name):
        made = await ada.koach.post(
            "/api/planned-workouts",
            json={
                "id": str(uuid4()),
                "local_date": day.isoformat(),
                "name": name,
                "activity_type": "strength",
            },
        )
        assert made.status_code == 200, made.text
        return made.json()["id"]

    upper = await plan(today, "Upper A")
    turn = await agent_turn(sessions, user_id)
    for position, day in enumerate((today, tomorrow)):
        drafted = await call_tool(
            sessions,
            _agent(user_id),
            turn,
            position,
            "record_training_session",
            {"local_date": day.isoformat(), "activity_type": "strength"},
        )
        assert drafted.status == "done", drafted.reply
    await offers_open(sessions, turn)
    # Planned after drafting: tomorrow's session was offered fulfilling none.
    lower = await plan(tomorrow, "Lower A")
    [offer] = await _offers(ada)
    assert [line["line"] for line in offer["lines"]] == [
        "Strength session today, marks \u201cUpper A\u201d done",
        "Strength session tomorrow",
    ]

    assert (await _apply(ada, offer["id"])).json()["offer"]["status"] == "applied"
    by_id = {i["id"]: i for i in await _plan_items(ada, today, tomorrow)}
    assert by_id[upper]["outcome"]["outcome"] == "done"
    assert by_id[upper]["outcome"]["source"] == "agent"
    assert by_id[lower]["outcome"] is None


async def test_a_refused_apply_shows_no_prompt_from_a_write_rolled_back(
    browsers, sessions, owner_engine
):
    ada, user_id, today = await _signed_in(browsers)
    rest = await ada.koach.post(
        "/api/planned-rest", json={"id": str(uuid4()), "local_date": today.isoformat()}
    )
    assert rest.status_code == 200, rest.text
    template = await ada.koach.post(
        "/api/templates",
        json={"id": str(uuid4()), "name": "Lower A", "activity_type": "strength"},
    )
    turn = await agent_turn(sessions, user_id)
    made = await call_tool(
        sessions,
        _agent(user_id),
        turn,
        0,
        "offer_changes",
        {
            "writes": [
                {
                    "tool": "record_training_session",
                    "arguments": {
                        "local_date": today.isoformat(),
                        "activity_type": "run",
                    },
                },
                {
                    "tool": "plan_workout",
                    "arguments": {
                        "local_date": (today + timedelta(days=1)).isoformat(),
                        "template_id": template.json()["id"],
                    },
                },
            ]
        },
    )
    assert made.status == "done", made.reply
    await offers_open(sessions, turn)
    await ada.koach.delete(f"/api/templates/{template.json()['id']}")

    refused = (await _apply(ada, made.result["offer_id"])).json()
    assert (refused["offer"]["status"], refused["offer"]["refused_position"]) == (
        "refused",
        2,
    )
    assert refused["replace_rest_offer"] is None
    assert await _scalar(owner_engine, "SELECT count(*) FROM training_sessions") == 0


async def test_a_turn_that_died_with_its_process_drops_its_offer(
    browsers, sessions, owner_engine, run_turn
):
    _, user_id, today = await _signed_in(browsers, "ask_first")
    stale = uuid4()
    async with unit_of_work(_agent(user_id), sessions) as session:
        await session.execute(
            text(
                "INSERT INTO turns (id, user_id, author, agent_id, status,"
                " started_at) VALUES (:t, :u, 'agent', 'koach', 'running',"
                " now() - interval '1 day')"
            ),
            {"t": stale, "u": user_id},
        )
    drafted = await call_tool(
        sessions,
        _agent(user_id),
        stale,
        0,
        "plan_rest",
        {"local_date": today.isoformat()},
    )
    assert drafted.status == "done", drafted.reply
    await run_turn(sessions, user_id, "Hello.")
    status = await _scalar(
        owner_engine, "SELECT status FROM offers WHERE turn_id = :t", t=stale
    )
    assert status == "dropped"
