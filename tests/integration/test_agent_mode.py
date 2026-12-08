"""The agent mode (T19, D20, AGT-20, constitution 4.1).

Only the person changes it, in the browser; the catalog's write wrapper reads
it `FOR SHARE` in the write's own transaction, so a change waits for a write in
flight (two connections).
"""

import asyncio
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text

from koach.services.agent_mode import change_agent_mode
from koach.services.profile import BrowserOnlyError
from koach.services.tools import (
    CatalogTool,
    ToolCallContext,
    ToolInput,
    ToolOutcome,
    call_tool,
)
from koach.services.unit_of_work import Actor, unit_of_work
from tests.integration import test_auth
from tests.integration.conversations import koach_conversation

_scalar = test_auth._scalar
_sign_in_settings = test_auth._sign_in_settings
app = test_auth.app
browsers = test_auth.browsers
sessions = test_auth.sessions

pytestmark = pytest.mark.anyio


class HeldIn(ToolInput):
    pass


async def _signed_in(browsers):
    browser = browsers()
    await browser.sign_in("ada")
    return browser, UUID((await browser.me()).json()["user_id"])


def _person(user_id: UUID) -> Actor:
    return Actor(user_id=user_id, source="person", interface="web")


def _agent(user_id: UUID) -> Actor:
    return Actor(user_id=user_id, source="agent", interface="agent", agent_id="koach")


async def _wait_until(check, what: str, attempts: int = 500) -> None:
    for _ in range(attempts):
        if await check():
            return
        await asyncio.sleep(0.01)
    raise AssertionError(f"timed out waiting for {what}")


async def test_apply_directly_is_the_default_and_the_person_changes_it(
    browsers, owner_engine
):
    ada, _ = await _signed_in(browsers)
    assert (await ada.koach.get("/api/agent-mode")).json() == {
        "agent_mode": "apply_directly",
        "external_agent_mode": "apply_directly",
    }
    assert (await ada.me()).json()["profile"]["agent_mode"] == "apply_directly"
    assert (await ada.me()).json()["profile"]["external_agent_mode"] == (
        "apply_directly"
    )

    changed = await ada.koach.put("/api/agent-mode", json={"agent_mode": "read_only"})
    assert changed.status_code == 200, changed.text
    # The built-in agent's mode only: outside agents keep their own (T80).
    assert changed.json() == {
        "agent_mode": "read_only",
        "external_agent_mode": "apply_directly",
    }
    assert (await ada.koach.get("/api/profile")).json()["agent_mode"] == "read_only"

    audited = "SELECT count(*) FROM audit_log WHERE table_name = 'profiles'"
    before = await _scalar(owner_engine, audited)
    # Setting the same mode again writes nothing.
    await ada.koach.put("/api/agent-mode", json={"agent_mode": "read_only"})
    assert await _scalar(owner_engine, audited) == before
    # Ask first is the third mode (T40); nothing else is one.
    asked = await ada.koach.put("/api/agent-mode", json={"agent_mode": "ask_first"})
    assert asked.json()["agent_mode"] == "ask_first"
    assert (await ada.koach.get("/api/profile")).json()["agent_mode"] == "ask_first"
    response = await ada.koach.put("/api/agent-mode", json={"agent_mode": "anything"})
    assert response.status_code == 422

    # Outside agents' mode changes on its own, and leaves the built-in one.
    external = await ada.koach.put(
        "/api/agent-mode/external", json={"external_agent_mode": "read_only"}
    )
    assert external.status_code == 200, external.text
    assert external.json() == {
        "agent_mode": "ask_first",
        "external_agent_mode": "read_only",
    }
    profile = (await ada.koach.get("/api/profile")).json()
    assert (profile["agent_mode"], profile["external_agent_mode"]) == (
        "ask_first",
        "read_only",
    )
    wrong = await ada.koach.put(
        "/api/agent-mode/external", json={"external_agent_mode": "anything"}
    )
    assert wrong.status_code == 422


async def test_an_agent_credential_cannot_change_the_mode(browsers, sessions):
    ada, user_id = await _signed_in(browsers)
    with pytest.raises(BrowserOnlyError):
        await change_agent_mode(sessions, _agent(user_id), "read_only")
    # An API key at the route is refused before anything runs.
    refused = await ada.koach.put(
        "/api/agent-mode",
        json={"agent_mode": "read_only"},
        headers={"Authorization": "Bearer koach-key"},
    )
    assert refused.status_code == 403
    assert refused.json()["error"]["code"] == "browser_session_required"
    with pytest.raises(BrowserOnlyError):
        await change_agent_mode(sessions, _agent(user_id), "read_only", external=True)
    refused = await ada.koach.put(
        "/api/agent-mode/external",
        json={"external_agent_mode": "read_only"},
        headers={"Authorization": "Bearer koach-key"},
    )
    assert refused.status_code == 403
    assert (await ada.koach.get("/api/agent-mode")).json()["agent_mode"] == (
        "apply_directly"
    )


async def test_changing_the_mode_waits_for_a_write_in_flight(
    browsers, sessions, owner_engine
):
    """Through the catalog's wrapper: the write holds the mode until it commits."""
    _, user_id = await _signed_in(browsers)
    in_write = asyncio.Event()
    finish_write = asyncio.Event()

    async def held_write(context: ToolCallContext, _: HeldIn) -> ToolOutcome:
        async with unit_of_work(context.actor, context.sessions) as session:
            await session.execute(
                text(
                    "INSERT INTO test_day_totals (id, user_id, day)"
                    " VALUES (:id, :u, '2026-11-29')"
                ),
                {"id": context.derived_id(), "u": context.actor.user_id},
            )
        in_write.set()
        await finish_write.wait()
        return ToolOutcome(reply=HeldIn(), result={"held": True})

    catalog = {
        "held_write": CatalogTool(
            "held_write", "Holds.", "PUT /api/agent-mode", HeldIn, held_write, True
        )
    }
    turn = uuid4()
    async with unit_of_work(_person(user_id), sessions) as session:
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
    # Connection one: the agent's write, inside the wrapper's transaction.
    writing = asyncio.create_task(
        call_tool(sessions, _agent(user_id), turn, 0, "held_write", {}, catalog)
    )
    await in_write.wait()
    # Connection two: the person's change, which must wait for the write.
    changing = asyncio.create_task(
        change_agent_mode(sessions, _person(user_id), "read_only")
    )

    async def blocked() -> bool:
        return bool(
            await _scalar(
                owner_engine,
                "SELECT count(*) FROM pg_stat_activity"
                " WHERE wait_event_type = 'Lock' AND query ILIKE '%FOR UPDATE%'",
            )
        )

    await _wait_until(blocked, "the mode change to wait on the write's lock")
    assert not changing.done()

    finish_write.set()
    assert (await writing).status == "done"
    assert (await changing).agent_mode == "read_only"
    # The write committed under the mode it read; the next one is refused.
    assert (
        await _scalar(
            owner_engine,
            "SELECT count(*) FROM test_day_totals WHERE user_id = :u",
            u=user_id,
        )
        == 1
    )
    after = await call_tool(
        sessions, _agent(user_id), turn, 1, "held_write", {}, catalog
    )
    assert after.reply == {"error": "agent_mode_read_only"}
