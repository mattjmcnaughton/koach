"""Several conversations (T81, ADR 0017): history, the 2-hour rule, agents, Stop.

Koach runs on the scripted stub model (T05), never a real one. Fixtures come
from test_conversation, which takes them from test_auth.
"""

# ruff: noqa: F811

from uuid import uuid4

import pytest
from pydantic_ai.messages import ModelRequest, TextPart, ToolCallPart, UserPromptPart
from sqlalchemy import text

from koach.domain.dates import SENT_LINE
from koach.services import conversation
from koach.services.models_stub import scripted_model
from tests.integration import test_auth
from tests.integration.test_conversation import (  # noqa: F401  (fixtures)
    _events,
    _no_reply_left_running,
    _person,
    _settled,
    _signed_in,
    _user,
    _wait_until,
    catalog,
    gate,
    koach_model,
)
from tests.integration.test_mcp import MCP, _key, _steps

_scalar = test_auth._scalar
_sign_in_settings = test_auth._sign_in_settings
app = test_auth.app
browsers = test_auth.browsers
sessions = test_auth.sessions

pytestmark = pytest.mark.anyio


def _said(messages) -> list[str]:
    """The person's words the model was given, in order, without their
    sent lines (T82)."""
    return [
        SENT_LINE.sub("", part.content)
        for message in messages
        if isinstance(message, ModelRequest)
        for part in message.parts
        if isinstance(part, UserPromptPart) and isinstance(part.content, str)
    ]


async def _send(client, said: str, conversation_id: str | None = None) -> list[dict]:
    body = {"id": str(uuid4()), "text": said}
    if conversation_id:
        body["conversation_id"] = conversation_id
    sent = await client.post("/api/conversation/turns", json=body)
    assert sent.status_code == 200, sent.text
    return _events(sent.text)


async def _listed(client, **params) -> dict:
    listed = await client.get("/api/conversations", params=params)
    assert listed.status_code == 200, listed.text
    return listed.json()


async def _age(owner_engine, conversation_id: str, hours: float) -> None:
    """Move a conversation's Turns `hours` into the past."""
    async with owner_engine.begin() as connection:
        await connection.execute(text("SET LOCAL session_replication_role = replica"))
        for table, column in (("turns", "conversation_id"), ("conversations", "id")):
            moved = "started_at" if table == "turns" else "last_turn_at"
            await connection.execute(
                text(
                    f"UPDATE {table} SET {moved} = {moved} - make_interval("
                    f"secs => :s) WHERE {column} = :c"
                ),
                {"s": hours * 3600, "c": conversation_id},
            )


async def test_two_conversations_histories_never_mix_in_the_model_input(
    browsers, koach_model
):
    ada, _ = await _signed_in(browsers)
    koach_model(scripted_model("Noted the oats."))
    breakfast = await _send(ada.koach, "Oats for breakfast", str(uuid4()))
    [first] = (await _listed(ada.koach))["conversations"]
    assert first["title"] == "Oats for breakfast"
    assert breakfast[-1]["type"] == "done"

    koach_model(scripted_model("Squats, got it."))
    other = str(uuid4())
    await _send(ada.koach, "Squats 5x5 at 225", other)
    seen = koach_model(scripted_model("Bench too."))
    await _send(ada.koach, "And bench 3x10", other)

    # The second conversation's model input holds only its own words.
    assert _said(seen[0]) == ["Squats 5x5 at 225", "And bench 3x10"]

    seen = koach_model(scripted_model("And a coffee."))
    await _send(ada.koach, "Plus a coffee", first["id"])
    assert _said(seen[0]) == ["Oats for breakfast", "Plus a coffee"]


async def test_tell_koach_resumes_under_two_hours_and_starts_new_after(
    browsers, koach_model, owner_engine
):
    ada, _ = await _signed_in(browsers)
    koach_model(scripted_model("Logged."))
    await _send(ada.koach, "Slept six hours")
    listed = await _listed(ada.koach)
    [chat] = listed["conversations"]
    # Just now: Tell Koach resumes it, and a Turn with no conversation joins it.
    assert listed["resume"] == chat["id"]

    await _age(owner_engine, chat["id"], 1)
    assert (await _listed(ada.koach))["resume"] == chat["id"]
    koach_model(scripted_model("Logged."))
    await _send(ada.koach, "Woke at 3")
    assert len((await _listed(ada.koach))["conversations"]) == 1

    await _age(owner_engine, chat["id"], 3)
    assert (await _listed(ada.koach))["resume"] is None
    koach_model(scripted_model("Logged."))
    await _send(ada.koach, "Lunch was a chicken bowl")
    titles = [c["title"] for c in (await _listed(ada.koach))["conversations"]]
    assert titles == ["Lunch was a chicken bowl", "Slept six hours"]


async def test_an_mcp_write_lands_in_that_agents_conversation(
    browsers, app, owner_engine
):
    browser, user_id, created = await _key(browsers, "Claude Code")
    async with app.state.mcp.serving():
        agent = MCP(app, created["key"])
        try:
            done = await agent.call("record_entry", _steps(uuid4()))
            assert done["isError"] is False, done
            await agent.call("read_profile", {})
        finally:
            await agent.client.aclose()

    listed = await _listed(browser.koach)
    [own] = listed["conversations"]
    assert (own["title"], own["started_by"], own["agent_name"]) == (
        "Claude Code",
        "external_agent",
        "Claude Code",
    )
    assert own["unread"] is True
    # One conversation per agent, whatever the hour: both calls landed in it.
    turns = (await browser.koach.get(f"/api/conversations/{own['id']}")).json()["turns"]
    assert [c["tool"] for t in turns for c in t["tool_calls"]] == [
        "record_entry",
        "read_profile",
    ]
    # The person can read it but not write in it.
    refused = await browser.koach.post(
        "/api/conversation/turns",
        json={"id": str(uuid4()), "text": "Hi", "conversation_id": own["id"]},
    )
    assert refused.status_code == 409
    assert refused.json()["error"]["code"] == "conversation_read_only"
    # Revoking the key leaves the conversation readable.
    await browser.koach.delete(f"/api/api-keys/{created['id']}")
    still = await browser.koach.get(f"/api/conversations/{own['id']}")
    assert still.status_code == 200 and len(still.json()["turns"]) == 1


async def test_open_offers_filter_and_archive(browsers, koach_model, owner_engine):
    ada, _ = await _signed_in(browsers)
    mode = await ada.koach.put("/api/agent-mode", json={"agent_mode": "ask_first"})
    assert mode.status_code == 200, mode.text
    write = {"kind": "steps", "local_date": "2026-11-29", "unit": "count"}
    offered = []
    for said, value in (("Steps 8123", "8123"), ("Steps again", "9000")):
        koach_model(
            scripted_model(
                ToolCallPart("record_entry", {**write, "value": value}), "Offered."
            )
        )
        events = await _send(ada.koach, said, str(uuid4()))
        offered.append(events[-1]["offer_id"])
    koach_model(scripted_model("Hello."))
    await _send(ada.koach, "Just saying hi", str(uuid4()))

    everything = await _listed(ada.koach)
    assert everything["open_offers"] == 2
    assert len(everything["conversations"]) == 3
    # The list pages back by last Turn, as Show older reads it.
    [newest_chat] = (await _listed(ada.koach, limit=1))["conversations"]
    rest = await _listed(ada.koach, before=newest_chat["last_turn_at"])
    assert [c["id"] for c in rest["conversations"]] == [
        c["id"] for c in everything["conversations"][1:]
    ]
    only = await _listed(ada.koach, open_offers="true")
    assert [c["title"] for c in only["conversations"]] == ["Steps again", "Steps 8123"]
    assert all(c["open_offers"] == 1 for c in only["conversations"])
    # Each offer names its conversation, so its link opens there at its Turn.
    newest = (
        await ada.koach.get("/api/offers", params={"status": "open", "limit": 1})
    ).json()["offers"][0]
    assert newest["conversation_id"] == only["conversations"][0]["id"]
    assert newest["turn_id"] == only["conversations"][0]["open_offer_turn_id"]

    # Archiving hides it from the list, deletes nothing, and can be undone.
    hi = everything["conversations"][0]["id"]
    archived = await ada.koach.patch(
        f"/api/conversations/{hi}", json={"archived": True}
    )
    assert archived.json()["archived"] is True
    assert hi not in [c["id"] for c in (await _listed(ada.koach))["conversations"]]
    assert (await ada.koach.get(f"/api/conversations/{hi}")).status_code == 200
    renamed = await ada.koach.patch(
        f"/api/conversations/{hi}", json={"title": "Hello", "archived": False}
    )
    assert (renamed.json()["title"], renamed.json()["archived"]) == ("Hello", False)
    # An archived chat's open offer still waits, so Open offers keeps listing it.
    steps = only["conversations"][1]["id"]
    await ada.koach.patch(f"/api/conversations/{steps}", json={"archived": True})
    assert steps not in [c["id"] for c in (await _listed(ada.koach))["conversations"]]
    still = await _listed(ada.koach, open_offers="true")
    assert [c["id"] for c in still["conversations"]] == [
        c["id"] for c in only["conversations"]
    ]


async def test_stop_saves_the_words_so_far_as_the_reply(
    sessions, koach_model, gate, owner_engine
):
    user_id = await _user(sessions)
    koach_model(
        scripted_model(
            [TextPart("Half a thought"), ToolCallPart("wait_here", {})], "end"
        )
    )
    started = await conversation.start_reply(
        sessions, _person(user_id), uuid4(), "Think about it"
    )
    assert isinstance(started, conversation.StartedReply)

    async def reached() -> bool:
        return gate.reached == 1

    await _wait_until(reached, "the reply to reach its tool")
    assert await conversation.stop_reply(_person(user_id), started.agent_turn_id)
    await _settled(started)
    async with owner_engine.connect() as connection:
        status, words = (
            await connection.execute(
                text("SELECT status, text FROM turns WHERE id = :t"),
                {"t": started.agent_turn_id},
            )
        ).one()
    assert status == "done"
    assert words == "Half a thought"
    assert started.reply.events[-1]["type"] == "done"
    # Stopping again, or a reply that ended, changes nothing.
    assert not await conversation.stop_reply(_person(user_id), started.agent_turn_id)
