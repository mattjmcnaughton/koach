"""The MCP server at /mcp over real Streamable HTTP JSON-RPC (T21, D15, TDD 8a).

API keys as Bearer tokens; the catalog as the tool list; writes saved as tool
calls on the key's Turn with its name; the agent mode; revocation; and keys
refused at /api. Synthetic data only.
"""

from uuid import UUID, uuid4

import httpx
import pytest

from koach.mcp import NOT_OVER_MCP, offered
from koach.services.tools import (
    CATALOG,
    PERSON_ONLY,
    CatalogTool,
    ToolOutcome,
)
from tests.integration import test_auth
from tests.integration.conversations import all_turns

ORIGIN = test_auth.ORIGIN
_scalar = test_auth._scalar
_sign_in_settings = test_auth._sign_in_settings
app = test_auth.app
browsers = test_auth.browsers
sessions = test_auth.sessions

pytestmark = pytest.mark.anyio


class MCP:
    """An external agent: JSON-RPC over HTTP with its key, and no Origin."""

    def __init__(self, app, key: str | None) -> None:
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url=ORIGIN, timeout=30
        )
        self.key = key
        self.sequence = 0

    async def request(self, method: str, params=None, headers=None):
        self.sequence += 1
        auth = {"Authorization": f"Bearer {self.key}"} if self.key else {}
        return await self.client.post(
            "/mcp",
            json={
                "jsonrpc": "2.0",
                "id": self.sequence,
                "method": method,
                "params": params or {},
            },
            headers={
                "MCP-Protocol-Version": "2025-06-18",
                "Accept": "application/json, text/event-stream",
                **auth,
                **(headers or {}),
            },
        )

    async def tools(self) -> list[dict]:
        response = await self.request("tools/list")
        assert response.status_code == 200, response.text
        return response.json()["result"]["tools"]

    async def call(self, name: str, arguments: dict) -> dict:
        response = await self.request(
            "tools/call", {"name": name, "arguments": arguments}
        )
        assert response.status_code == 200, response.text
        return response.json()["result"]


@pytest.fixture
async def served(app):
    async with app.state.mcp.serving():
        yield app


@pytest.fixture
async def agents(served):
    opened: list[MCP] = []

    def open_agent(key: str | None) -> MCP:
        opened.append(MCP(served, key))
        return opened[-1]

    yield open_agent
    for agent in opened:
        await agent.client.aclose()


async def _key(browsers, name: str = "Claude Code", user: str = "ada"):
    browser = browsers()
    await browser.sign_in(user)
    user_id = UUID((await browser.me()).json()["user_id"])
    created = await browser.koach.post(
        "/api/api-keys", json={"id": str(uuid4()), "name": name}
    )
    assert created.status_code == 200, created.text
    return browser, user_id, created.json()


def _steps(entry_id: UUID, value: str = "8123") -> dict:
    return {
        "id": str(entry_id),
        "kind": "steps",
        "local_date": "2026-11-29",
        "value": value,
        "unit": "count",
    }


async def test_the_tool_list_is_the_catalog_without_clarifying(browsers, agents):
    _, _, created = await _key(browsers)
    tools = await agents(created["key"]).tools()
    assert {t["name"] for t in tools} == set(CATALOG) - NOT_OVER_MCP
    by_name = {t["name"]: t for t in tools}
    assert by_name["read_profile"]["annotations"]["readOnlyHint"] is True
    assert by_name["record_entry"]["annotations"]["readOnlyHint"] is False
    # A create takes the agent's own ID.
    assert "id" in by_name["record_entry"]["inputSchema"]["required"]


async def test_a_key_works_at_mcp_and_is_refused_at_api(browsers, agents):
    browser, _, created = await _key(browsers)
    key = created["key"]
    profile = await agents(key).call("read_profile", {})
    assert profile["isError"] is False
    assert profile["structuredContent"]["agent_mode"] == "apply_directly"
    api = httpx.AsyncClient(
        transport=httpx.ASGITransport(app=browser.koach._transport.app),
        base_url=ORIGIN,
    )
    async with api:
        for path in ("/api/profile", "/api/entries?from=2026-11-01&to=2026-11-29"):
            refused = await api.get(path, headers={"Authorization": f"Bearer {key}"})
            assert refused.status_code == 403, path
            assert refused.json()["error"]["code"] == "browser_session_required"
    # No key, or an unknown one, gets nothing.
    assert (await agents(None).request("tools/list")).status_code == 401
    assert (await agents("synthetic-unknown").request("tools/list")).status_code == 401
    # A browser is refused, even with a key.
    browsered = await agents(key).request("tools/list", headers={"Origin": ORIGIN})
    assert browsered.status_code == 403
    assert browsered.headers["cache-control"] == "no-store"


async def test_a_revoked_key_is_refused_on_its_next_call(browsers, agents):
    browser, _, created = await _key(browsers)
    agent = agents(created["key"])
    assert (await agent.call("read_profile", {}))["isError"] is False
    await browser.koach.delete(f"/api/api-keys/{created['id']}")
    assert (await agent.request("tools/list")).status_code == 401


async def test_a_key_off_the_allowlist_is_refused(browsers, agents, monkeypatch):
    _, _, created = await _key(browsers)
    monkeypatch.setattr(test_auth.settings, "sign_up_allowlist", "grace@example.test")
    assert (await agents(created["key"]).request("tools/list")).status_code == 401


async def test_an_mcp_write_is_a_tool_call_on_the_keys_turn_with_its_name(
    browsers, agents, owner_engine
):
    browser, user_id, created = await _key(browsers)
    agent = agents(created["key"])
    entry_id = uuid4()
    recorded = await agent.call("record_entry", _steps(entry_id))
    assert recorded["isError"] is False, recorded
    assert recorded["structuredContent"]["entry_id"] == str(entry_id)
    # A retry with the same ID returns the original and records nothing new.
    again = await agent.call("record_entry", _steps(entry_id))
    assert again["structuredContent"]["entry_id"] == str(entry_id)
    # The same ID with other input is a conflict.
    other = await agent.call("record_entry", _steps(entry_id, "9000"))
    assert other["isError"] is True
    assert "conflict" in other["content"][0]["text"]

    entry = (await browser.koach.get(f"/api/entries/{entry_id}")).json()
    assert entry["source"] == "agent"
    assert entry["agent_id"] == created["id"]
    assert entry["measurement"]["value"] == "8123"
    # The log names the key, never its ID (LOG-2), on one entry and in a day's list.
    assert entry["agent_name"] == "Claude Code"
    day = entry["local_date"]
    listed = (
        await browser.koach.get("/api/entries", params={"from": day, "to": day})
    ).json()["entries"]
    assert [e["agent_name"] for e in listed if e["id"] == str(entry_id)] == [
        "Claude Code"
    ]

    audited = await _scalar(
        owner_engine,
        "SELECT count(*) FROM audit_log WHERE table_name = 'entries'"
        " AND interface = 'mcp' AND agent_id = :k",
        k=created["id"],
    )
    assert audited == 1
    # MCP writes carry their request's ID, as every other write does.
    assert (
        await _scalar(
            owner_engine,
            "SELECT count(*) FROM audit_log WHERE interface = 'mcp'"
            " AND coalesce(request_id, '') = ''",
        )
        == 0
    )

    turns = await all_turns(browser.koach)
    [turn] = [t for t in turns if t["agent_id"] == created["id"]]
    assert turn["agent_name"] == "Claude Code"
    assert turn["author"] == "agent" and turn["status"] == "done"
    calls = turn["tool_calls"]
    assert [c["tool"] for c in calls] == ["record_entry"] * 3
    assert [c["status"] for c in calls] == ["done", "done", "failed"]
    assert calls[0]["entry_id"] == str(entry_id)
    assert (
        await _scalar(
            owner_engine,
            "SELECT count(*) FROM entries WHERE user_id = :u",
            u=user_id,
        )
        == 1
    )


async def test_read_only_refuses_an_mcp_write_and_reads_still_work(
    browsers, agents, owner_engine
):
    browser, user_id, created = await _key(browsers)
    mode = await browser.koach.put(
        "/api/agent-mode/external", json={"external_agent_mode": "read_only"}
    )
    assert mode.status_code == 200
    agent = agents(created["key"])
    refused = await agent.call("record_entry", _steps(uuid4()))
    assert refused["isError"] is True
    assert refused["content"][0]["text"].startswith("agent_mode_read_only:")
    assert (
        await _scalar(
            owner_engine, "SELECT count(*) FROM entries WHERE user_id = :u", u=user_id
        )
        == 0
    )
    read = await agent.call("read_profile", {})
    assert read["structuredContent"]["external_agent_mode"] == "read_only"


async def test_concurrent_calls_take_distinct_positions(browsers, agents):
    import asyncio

    browser, _, created = await _key(browsers)
    agent = agents(created["key"])
    results = await asyncio.gather(
        *(agent.call("record_entry", _steps(uuid4(), str(n))) for n in range(5))
    )
    assert all(not r["isError"] for r in results)
    turns = await all_turns(browser.koach)
    [turn] = [t for t in turns if t["agent_id"] == created["id"]]
    positions = [c["position"] for c in turn["tool_calls"]]
    assert len(set(positions)) == 5


def test_mcp_never_offers_a_person_only_operation():
    """Even a catalog tool naming a PERSON_ONLY operation is not offered (ADR 0008)."""

    async def run(context, body):  # pragma: no cover - never offered
        return ToolOutcome(reply=CATALOG["read_profile"].input(), result={})

    sneaky = CatalogTool(
        name="create_api_key",
        description="Synthetic tool on a credential route.",
        operation="POST /api/api-keys",
        input=CATALOG["read_profile"].input,
        run=run,
        writes=True,
    )
    assert "POST /api/api-keys" in PERSON_ONLY
    names = {t.name for t in offered({**CATALOG, sneaky.name: sneaky})}
    assert names == set(CATALOG) - NOT_OVER_MCP


async def test_an_unknown_tool_is_refused_without_echoing_its_name(browsers, agents):
    _, _, created = await _key(browsers)
    refused = await agents(created["key"]).call("synthetic_marker_tool", {})
    assert refused["isError"] is True
    assert "synthetic_marker_tool" not in str(refused)


async def test_external_turns_stay_out_of_the_built_in_agents_history(
    browsers, agents, sessions
):
    from koach.repositories.conversation import TurnRepository
    from koach.services.conversation import history_for
    from koach.services.unit_of_work import Actor, unit_of_work
    from tests.integration.conversations import koach_conversation

    browser, user_id, created = await _key(browsers)
    person = Actor(user_id=user_id, source="person", interface="web")
    async with unit_of_work(person, sessions) as session:
        turns = TurnRepository(session, user_id)
        asked = uuid4()
        await turns.create(
            asked,
            conversation_id=await koach_conversation(session, user_id),
            author="person",
            agent_id=None,
            reply_to=None,
            text="Synthetic question",
            status="done",
        )
    for n in range(3):
        await agents(created["key"]).call("record_entry", _steps(uuid4(), str(n)))
    async with sessions() as session:
        messages = await history_for(session, user_id, asked, uuid4(), time_zone="UTC")
    # Only the person's Turn: no external tool calls replayed to the model.
    assert len(messages) == 1
    assert "record_entry" not in str(messages)
