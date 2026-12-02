"""Offers over MCP: one call, one offer, on a Turn of its own (T59, ADR 0012).

R3 TDD 6, D37, D38, constitution 2.1, 2.2, 3.4, 4.1 to 4.3, 8.2. Driven over
real Streamable HTTP JSON-RPC with an API key (T57 is not needed: a connection
is a key in every way). Expected lines are written by hand from the person's
terms, never taken from the code. Synthetic data only.
"""

import asyncio
import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import (
    InMemorySpanExporter,
)

from koach.domain.dates import local_date
from koach.mcp import offered
from koach.services import oauth
from koach.services.offers.external import MAX_OPEN
from koach.services.tools import CATALOG, PERSON_ONLY
from koach.telemetry import ScrubbingSpanExporter
from tests.integration import test_auth, test_mcp
from tests.integration.conversations import all_turns

_scalar = test_auth._scalar
_sign_in_settings = test_auth._sign_in_settings
app = test_auth.app
browsers = test_auth.browsers
sessions = test_auth.sessions
served = test_mcp.served
agents = test_mcp.agents

pytestmark = pytest.mark.anyio

# Every audited write but the record of agent Turns, their calls and offers,
# and a key's `last_used_at`.
WRITTEN = (
    "SELECT count(*) FROM audit_log WHERE table_name NOT IN"
    " ('tool_calls', 'turns', 'conversations', 'offers', 'offer_writes',"
    " 'api_keys')"
)
HINT = "In Ask first, offer changes that depend on each other together with"


async def _key(browser, name: str = "Claude Code") -> dict:
    created = await browser.koach.post(
        "/api/api-keys", json={"id": str(uuid4()), "name": name}
    )
    assert created.status_code == 200, created.text
    return created.json()


async def _ada(browsers, mode: str):
    browser = browsers()
    await browser.sign_in("ada")
    user_id = UUID((await browser.me()).json()["user_id"])
    await _mode(browser, mode)
    zone = (await browser.koach.get("/api/profile")).json()["time_zone"]
    return browser, user_id, local_date(datetime.now(UTC), zone)


async def _mode(browser, mode: str) -> None:
    """Outside agents' mode, which governs /mcp (T80); the built-in's matches."""
    changed = await browser.koach.put("/api/agent-mode", json={"agent_mode": mode})
    assert changed.status_code == 200, changed.text
    changed = await browser.koach.put(
        "/api/agent-mode/external", json={"external_agent_mode": mode}
    )
    assert changed.status_code == 200, changed.text


def _steps(entry_id, day, value: str = "8000") -> dict:
    return {
        "id": str(entry_id),
        "kind": "steps",
        "local_date": day.isoformat(),
        "value": value,
        "unit": "count",
    }


def _rest(day) -> dict:
    return {
        "tool": "plan_rest",
        "arguments": {"id": str(uuid4()), "local_date": day.isoformat()},
    }


async def _offers(browser, **params) -> list[dict]:
    response = await browser.koach.get("/api/offers", params=params)
    assert response.status_code == 200, response.text
    return response.json()["offers"]


async def _turns(browser) -> list[dict]:
    return await all_turns(browser.koach)


def _made(result: dict) -> dict:
    assert result["isError"] is False, result
    return result["structuredContent"]


def _error(result: dict) -> str:
    assert result["isError"] is True, result
    return result["content"][0]["text"]


# --- Ask first ----------------------------------------------------------------


async def test_ask_first_offers_one_write_on_its_own_turn_and_applies_it_as_the_key(
    browsers, agents, owner_engine
):
    ada, _, today = await _ada(browsers, "ask_first")
    key = await _key(ada)
    agent = agents(key["key"])
    entry = uuid4()
    before = await _scalar(owner_engine, WRITTEN)

    first = await agent.call("record_entry", _steps(entry, today))
    # Nothing is recorded until the person applies it (constitution 2.1).
    assert await _scalar(owner_engine, WRITTEN) == before
    assert (await ada.koach.get(f"/api/entries/{entry}")).status_code == 404
    reply = _made(first)
    assert reply.get("offered") is True, reply
    assert reply["line"] == {"untrusted_text": "Steps today: 8,000"}
    assert reply["created_id"] == str(entry)

    # The same call again returns the same offer, and saves no second call.
    again = await agent.call("record_entry", _steps(entry, today))
    assert again["structuredContent"]["offer_id"] == reply["offer_id"]
    opened = await _offers(ada, status="open")
    assert [o["id"] for o in opened] == [reply["offer_id"]]
    waiting = opened[0]
    assert [line["line"] for line in waiting["lines"]] == ["Steps today: 8,000"]
    assert waiting["title"] is None

    # A Turn of its own, named for the key, with the call at position 0, and
    # no empty Turn for the hour beside it.
    agent_turns = [t for t in await _turns(ada) if t["author"] == "agent"]
    assert [t["offer"] is not None for t in agent_turns] == [True]
    own = agent_turns[0]
    assert (own["agent_name"], own["text"]) == ("Claude Code", None)
    assert own["offer"]["id"] == reply["offer_id"]
    assert [(c["tool"], c["position"]) for c in own["tool_calls"]] == [
        ("record_entry", 0)
    ]
    assert (
        await _scalar(
            owner_engine,
            "SELECT count(*) FROM tool_calls WHERE tool = 'record_entry'",
        )
        == 1
    )

    applied = await ada.koach.post(f"/api/offers/{reply['offer_id']}/apply")
    assert applied.json()["offer"]["status"] == "applied", applied.text
    recorded = (await ada.koach.get(f"/api/entries/{entry}")).json()
    assert (recorded["source"], recorded["agent_name"]) == ("agent", "Claude Code")
    # Its retry still returns it, closed, and creates nothing more.
    closed = await agent.call("record_entry", _steps(entry, today))
    assert closed["structuredContent"]["status"] == "applied"
    assert len(await _offers(ada)) == 1


async def test_a_write_that_needs_another_open_offer_is_refused_with_the_hint(
    browsers, agents, owner_engine
):
    ada, _, _ = await _ada(browsers, "apply_directly")
    agent = agents((await _key(ada))["key"])
    season = _made(
        await agent.call(
            "create_season",
            {"id": str(uuid4()), "name": "Winter cut", "starts_on": "2026-11-23"},
        )
    )["season"]["id"]
    goal = await agent.call(
        "add_goal",
        {
            "id": str(uuid4()),
            "season_id": season,
            "title": "Waist at most 86 cm",
            "kind": "reach",
            "reads": "goal_values",
            "direction": "at_most",
            "threshold": "86",
            "unit": "cm",
            "started_on": "2026-11-23",
            "first_system": {"title": "Measure on Sundays"},
        },
    )
    assert goal["isError"] is False, goal
    await _mode(ada, "ask_first")
    # The reply names the ID applying would create: the one the agent chose.
    system = str(uuid4())
    offered_system = _made(
        await agent.call(
            "add_system",
            {
                "id": system,
                "goal_ids": [goal["structuredContent"]["goal"]["id"]],
                "title": "Walk after meals",
            },
        )
    )
    assert offered_system["offered"] is True
    assert offered_system["created_id"] == system
    habit = await agent.call(
        "add_habit",
        {
            "id": str(uuid4()),
            "system_id": system,
            "title": "Walked",
            "started_on": "2026-11-23",
            "period": "day",
            "measure": "check_in",
        },
    )
    text = _error(habit)
    assert text.startswith("not_found") and HINT in text, text
    assert len(await _offers(ada, status="open")) == 1


async def test_two_identical_writes_at_once_make_one_offer(
    browsers, agents, owner_engine
):
    ada, _, _ = await _ada(browsers, "ask_first")
    agent = agents((await _key(ada))["key"])
    change = {"activity_level": "very_active"}
    first, second = await asyncio.gather(
        agent.call("edit_profile", change), agent.call("edit_profile", change)
    )
    assert (
        first["structuredContent"]["offer_id"]
        == (second["structuredContent"]["offer_id"])
    )
    assert await _scalar(owner_engine, "SELECT count(*) FROM offers") == 1
    # Other input is another offer.
    other = await agent.call("edit_profile", {"activity_level": "sedentary"})
    assert (
        other["structuredContent"]["offer_id"]
        != (first["structuredContent"]["offer_id"])
    )


# --- offer_changes --------------------------------------------------------------


async def test_offer_changes_is_one_offer_on_its_own_turn_and_reads_stay_hourly(
    browsers, agents, owner_engine
):
    ada, _, today = await _ada(browsers, "apply_directly")
    agent = agents((await _key(ada))["key"])
    monday = today + timedelta(days=7 - today.weekday())
    assert (await agent.call("read_profile", {}))["isError"] is False
    direct = await agent.call("plan_rest", _rest(today)["arguments"])
    assert direct["isError"] is False, direct

    template = str(uuid4())
    offer_id = str(uuid4())
    body = {
        "id": offer_id,
        "title": "Lower A next week",
        "message": "You asked for a squat day: **here** <b>it is</b>.",
        "writes": [
            {
                "tool": "create_template",
                "arguments": {
                    "id": template,
                    "name": "Lower A",
                    "activity_type": "strength",
                },
            },
            _rest(monday + timedelta(days=1)),
            {
                "tool": "plan_workout",
                "arguments": {
                    "id": str(uuid4()),
                    "local_date": monday.isoformat(),
                    "template_id": template,
                },
            },
        ],
    }
    made = await agent.call("offer_changes", body)
    assert made["isError"] is False, made
    reply = made["structuredContent"]
    assert (reply["offer_id"], reply["status"]) == (offer_id, "open")
    assert len(reply["lines"]) == 3
    assert reply["count"] == {"template": 1, "rest day": 1, "workout": 1}
    # Nothing it holds exists yet.
    assert (await ada.koach.get("/api/templates")).json()["templates"] == []

    # A repeat returns it; the same id with other writes is a conflict.
    again = await agent.call("offer_changes", body)
    assert again["structuredContent"] == reply
    other = await agent.call("offer_changes", {**body, "writes": body["writes"][:1]})
    assert _error(other).startswith("conflict")

    # A write its dry run refuses stores nothing but the failed call, and the
    # error names its position.
    offers_before = await _scalar(owner_engine, "SELECT count(*) FROM offers")
    turns_before = await _scalar(owner_engine, "SELECT count(*) FROM turns")
    refused = await agent.call(
        "offer_changes",
        {
            "id": str(uuid4()),
            "writes": [
                _rest(monday + timedelta(days=2)),
                {
                    "tool": "plan_workout",
                    "arguments": {
                        "id": str(uuid4()),
                        "local_date": monday.isoformat(),
                        "template_id": str(uuid4()),
                    },
                },
            ],
        },
    )
    text = _error(refused)
    # The template does not exist: a field the plan service refuses.
    assert text.startswith("validation_failed") and text.endswith(
        "(write 2 of offer_changes)"
    )
    assert await _scalar(owner_engine, "SELECT count(*) FROM offers") == offers_before
    assert await _scalar(owner_engine, "SELECT count(*) FROM turns") == turns_before
    assert (await agent.call("read_offers", {"status": "open"}))["isError"] is False

    turns = await _turns(ada)
    [own] = [t for t in turns if t["offer"]]
    # Its text is the message, stored as sent: the screen shows it as text.
    assert own["text"] == body["message"]
    assert own["offer"]["title"] == "Lower A next week"
    assert [(c["tool"], c["position"]) for c in own["tool_calls"]] == [
        ("offer_changes", 0)
    ]
    hourly = sorted(
        (c for t in turns if not t["offer"] for c in t["tool_calls"]),
        key=lambda c: c["position"],
    )
    assert [(c["tool"], c["status"]) for c in hourly] == [
        ("read_profile", "done"),
        ("plan_rest", "done"),
        # The conflict and the dry run's refusal; the repeat saved nothing.
        ("offer_changes", "failed"),
        ("offer_changes", "failed"),
        ("read_offers", "done"),
    ]

    applied = await ada.koach.post(f"/api/offers/{offer_id}/apply")
    assert applied.json()["offer"]["status"] == "applied", applied.text
    [lower] = (await ada.koach.get("/api/templates")).json()["templates"]
    assert lower["id"] == template


async def test_a_50_write_offer_runs_its_dry_run_once(browsers, agents, monkeypatch):
    ada, _, today = await _ada(browsers, "apply_directly")
    agent = agents((await _key(ada))["key"])
    runs = []
    plan_rest = CATALOG["plan_rest"]

    async def counted(context, body):
        runs.append(body.local_date)
        return await plan_rest.run(context, body)

    monkeypatch.setitem(CATALOG, "plan_rest", replace(plan_rest, run=counted))
    days = [today + timedelta(days=n) for n in range(1, 51)]
    made = await agent.call(
        "offer_changes", {"id": str(uuid4()), "writes": [_rest(d) for d in days]}
    )
    assert made["isError"] is False, made
    assert made["structuredContent"]["count"] == {"rest day": 50}
    # Once each, in order; R2's dry run per write would run 1,275.
    assert runs == days
    too_many = await agent.call(
        "offer_changes",
        {"id": str(uuid4()), "writes": [_rest(today)] * 51},
    )
    assert _error(too_many).startswith("validation_failed")


# --- Read only, the cap and revoking ---------------------------------------------


async def test_read_only_refuses_offering_and_no_tool_applies_or_declines(
    browsers, agents, owner_engine
):
    ada, _, today = await _ada(browsers, "read_only")
    agent = agents((await _key(ada))["key"])
    refused = await agent.call(
        "offer_changes", {"id": str(uuid4()), "writes": [_rest(today)]}
    )
    assert _error(refused).startswith("agent_mode_read_only")
    assert await _scalar(owner_engine, "SELECT count(*) FROM offers") == 0
    listed = {t["name"] for t in await agent.tools()}
    assert {"offer_changes", "read_offers", "read_offer"} <= listed
    deciding = {
        "POST /api/offers/{offer_id}/apply",
        "POST /api/offers/{offer_id}/decline",
    }
    assert deciding <= PERSON_ONLY.keys()
    assert not {t.operation for t in offered(CATALOG)} & deciding
    for name in ("apply_offer", "decline_offer"):
        assert _error(await agent.call(name, {})).startswith("unknown_tool")


async def test_an_agent_leaves_at_most_20_offers_open_and_another_still_offers(
    browsers, agents
):
    ada, _, today = await _ada(browsers, "ask_first")
    claude = agents((await _key(ada))["key"])
    for n in range(MAX_OPEN):
        made = await claude.call(
            "plan_rest",
            {"id": str(uuid4()), "local_date": (today + timedelta(days=n)).isoformat()},
        )
        assert made["isError"] is False, (n, made)
    assert MAX_OPEN == 20
    over = await claude.call(
        "plan_rest", {"id": str(uuid4()), "local_date": today.isoformat()}
    )
    text = _error(over)
    assert text.startswith("too_many_open_offers") and "apply or decline" in text
    other = agents((await _key(ada, "Codex"))["key"])
    assert (
        await other.call(
            "plan_rest", {"id": str(uuid4()), "local_date": today.isoformat()}
        )
    )["isError"] is False
    # Declining one frees a place.
    first = (await _offers(ada, status="open"))[-1]
    await ada.koach.post(f"/api/offers/{first['id']}/decline")
    assert (
        await claude.call(
            "plan_rest", {"id": str(uuid4()), "local_date": today.isoformat()}
        )
    )["isError"] is False


async def test_revoking_the_key_closes_its_open_offers(
    browsers, agents, owner_engine, sessions
):
    ada, user_id, today = await _ada(browsers, "ask_first")
    key = await _key(ada)
    claude = agents(key["key"])
    codex = await _key(ada, "Codex")
    other = agents(codex["key"])
    made = await claude.call("record_entry", _steps(uuid4(), today))
    kept = await other.call("record_entry", _steps(uuid4(), today, "9000"))
    turned_down = (await claude.call("record_entry", _steps(uuid4(), today, "7000")))[
        "structuredContent"
    ]["offer_id"]
    declined = await ada.koach.post(f"/api/offers/{turned_down}/decline")
    assert declined.status_code == 200, declined.text
    revoked = await ada.koach.delete(f"/api/api-keys/{key['id']}")
    assert revoked.status_code == 200, revoked.text
    offer_id = made["structuredContent"]["offer_id"]
    closed = (await ada.koach.get(f"/api/offers/{offer_id}")).json()
    assert closed["status"] == "declined"
    # The card reads "Closed: Claude Code was disconnected" (R3 TDD 9, Q10).
    assert (closed["agent_name"], closed["disconnected"]) == ("Claude Code", True)
    # The person's own Not now, before the revoke, still reads as theirs.
    earlier = (await ada.koach.get(f"/api/offers/{turned_down}")).json()
    assert (earlier["status"], earlier["disconnected"]) == ("declined", False)
    # Same transaction as the revoke.
    assert await _scalar(
        owner_engine,
        "SELECT o.decided_at = k.revoked_at FROM offers o, api_keys k"
        " WHERE o.id = :o AND k.id = :k",
        o=offer_id,
        k=key["id"],
    )
    apply = await ada.koach.post(f"/api/offers/{offer_id}/apply")
    assert (apply.status_code, apply.json()["error"]["code"]) == (409, "offer_closed")
    still = kept["structuredContent"]["offer_id"]
    open_one = (await ada.koach.get(f"/api/offers/{still}")).json()
    assert (open_one["status"], open_one["disconnected"]) == ("open", False)
    # Today's line names the newest open offer's agent (Q4).
    [newest] = await _offers(ada, status="open", limit="1")
    assert (newest["id"], newest["agent_name"]) == (still, "Codex")

    # A replayed code or refresh token revokes its connection the same way.
    async with sessions() as session, session.begin():
        await oauth._revoke(session, user_id, UUID(codex["id"]))
    closed = (await ada.koach.get(f"/api/offers/{still}")).json()
    assert (closed["status"], closed["disconnected"]) == ("declined", True)


# --- Outside agents' own mode (T80, ADR 0020) ---------------------------------------


async def _external(browser, mode: str) -> None:
    changed = await browser.koach.put(
        "/api/agent-mode/external", json={"external_agent_mode": mode}
    )
    assert changed.status_code == 200, changed.text


def _goal(season: str, title: str) -> dict:
    return {
        "id": str(uuid4()),
        "season_id": season,
        "title": title,
        "kind": "reach",
        "reads": "goal_values",
        "direction": "at_most",
        "threshold": "86",
        "unit": "cm",
        "started_on": "2026-11-23",
        "first_system": {"title": "Measure on Sundays"},
    }


async def test_outside_agents_mode_is_their_own_and_apply_directly_writes_at_once(
    browsers, agents, owner_engine
):
    """Plan 4.1: Apply directly by default whatever the built-in agent's mode;
    Ask first offers; Read only refuses; the audit names the key."""
    # The built-in agent is in Ask first; outside agents keep their default.
    ada, user_id, _ = await _ada(browsers, "ask_first")
    await _external(ada, "apply_directly")
    profile = (await ada.koach.get("/api/profile")).json()
    assert (profile["agent_mode"], profile["external_agent_mode"]) == (
        "ask_first",
        "apply_directly",
    )
    key = await _key(ada)
    agent = agents(key["key"])
    assert _made(await agent.call("read_profile", {}))["external_agent_mode"] == (
        "apply_directly"
    )

    # Apply directly: a season and a goal exist at once, with no offer.
    season = _made(
        await agent.call(
            "create_season",
            {"id": str(uuid4()), "name": "Winter cut", "starts_on": "2026-11-23"},
        )
    )["season"]["id"]
    made = _made(await agent.call("add_goal", _goal(season, "Waist at most 86 cm")))
    goal_id = made["goal"]["id"]
    assert "offered" not in made
    goals = (await ada.koach.get(f"/api/seasons/{season}")).json()["goals"]
    assert [g["goal"]["title"] for g in goals] == ["Waist at most 86 cm"]
    assert await _offers(ada, status="open") == []
    # The audit row names the agent: its key, over MCP.
    audited = await _scalar(
        owner_engine,
        "SELECT source || ' ' || agent_id || ' ' || interface FROM audit_log"
        " WHERE table_name = 'goals' AND operation = 'INSERT'"
        " AND after->>'id' = :g",
        g=goal_id,
    )
    assert audited == f"agent {key['id']} mcp"

    # Ask first: the same kind of write is an offer of one write (T59).
    await _external(ada, "ask_first")
    before = await _scalar(owner_engine, WRITTEN)
    second = _goal(season, "Waist at most 84 cm")
    offered = _made(await agent.call("add_goal", second))
    assert offered["offered"] is True, offered
    assert "waiting in Koach" in offered["note"]
    assert await _scalar(owner_engine, WRITTEN) == before
    [card] = await _offers(ada, status="open")
    assert card["id"] == offered["offer_id"]
    # Once applied, a retry returns it as it stands, no longer "waiting".
    applied = await ada.koach.post(f"/api/offers/{card['id']}/apply")
    assert applied.json()["offer"]["status"] == "applied", applied.text
    again = _made(await agent.call("add_goal", second))
    assert (again["status"], again["note"]) == ("applied", None)

    # Read only: refused with the named error, and nothing changes.
    await _external(ada, "read_only")
    before = await _scalar(owner_engine, WRITTEN)
    refused = await agent.call("add_goal", _goal(season, "Waist at most 82 cm"))
    assert "You › External agents" in _error(refused)
    assert _error(refused).startswith("agent_mode_read_only:")
    assert await _scalar(owner_engine, WRITTEN) == before
    assert await _offers(ada, status="open") == []


# --- ALWAYS_OFFERS: Instructions and skills (T52) ---------------------------------


@pytest.mark.parametrize("mode", ["ask_first", "apply_directly"])
async def test_edit_instructions_is_offered_over_mcp_in_either_mode(
    browsers, agents, owner_engine, mode
):
    """On `ALWAYS_OFFERS` (T52): one write offered in Ask first and Apply directly."""
    ada, _, _ = await _ada(browsers, mode)
    agent = agents((await _key(ada))["key"])
    before = await _scalar(owner_engine, WRITTEN)
    made = await agent.call(
        "edit_instructions",
        {"text": "Synthetic: keep replies short.", "expected_revision": 0},
    )
    offer_id = made["structuredContent"]["offer_id"]
    assert made["structuredContent"]["offered"] is True, made
    # The reply tells the agent the change waits in Koach (T80).
    assert "waiting in Koach" in made["structuredContent"]["note"]
    assert await _scalar(owner_engine, WRITTEN) == before
    assert (await ada.koach.get("/api/agent/instructions")).json()["revision"] == 0
    applied = await ada.koach.post(f"/api/offers/{offer_id}/apply")
    assert applied.json()["offer"]["status"] == "applied", applied.text
    saved = (await ada.koach.get("/api/agent/instructions")).json()
    assert (saved["text"], saved["revision"]) == ("Synthetic: keep replies short.", 1)
    await _mode(ada, "read_only")
    refused = await agent.call(
        "edit_instructions", {"text": "Synthetic.", "expected_revision": 1}
    )
    assert _error(refused).startswith("agent_mode_read_only")


# --- telemetry ---------------------------------------------------------------------


async def test_no_span_holds_an_offers_message_or_write_arguments(
    browsers, app, app_engine, agents
):
    exported = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(ScrubbingSpanExporter(exported)))
    FastAPIInstrumentor.instrument_app(app, tracer_provider=provider)
    sqlalchemy = SQLAlchemyInstrumentor()
    sqlalchemy.instrument(engine=app_engine.sync_engine, tracer_provider=provider)
    message, title, name = "Synthetic-msg-4e1d", "Synthetic-title-77", "Synth-tpl-9c2b"
    try:
        ada, _, today = await _ada(browsers, "ask_first")
        agent = agents((await _key(ada))["key"])
        made = await agent.call(
            "offer_changes",
            {
                "id": str(uuid4()),
                "title": title,
                "message": message,
                "writes": [
                    {
                        "tool": "create_template",
                        "arguments": {
                            "id": str(uuid4()),
                            "name": name,
                            "activity_type": "strength",
                        },
                    }
                ],
            },
        )
        assert made["isError"] is False, made
        one = await agent.call("record_entry", _steps(uuid4(), today, "7321"))
        assert one["isError"] is False, one
    finally:
        sqlalchemy.uninstrument()
        FastAPIInstrumentor.uninstrument_app(app)
    spans = exported.get_finished_spans()
    traced = json.dumps(
        [
            {
                "name": s.name,
                "attributes": dict(s.attributes or {}),
                "events": [dict(e.attributes or {}) for e in s.events],
            }
            for s in spans
        ],
        default=str,
    )
    # The offer's own writes were traced, so their absence below means something.
    assert "INSERT INTO offers" in traced
    assert "INSERT INTO offer_writes" in traced
    for secret in (message, title, name, "7321"):
        assert secret not in traced
