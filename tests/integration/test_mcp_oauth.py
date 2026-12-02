"""An OAuth connection at /mcp acts exactly as an API key (T57, R3 TDD 5.6, ADR 0008).

The fake client of `test_oauth_flow` connects, then calls the MCP server over
real Streamable HTTP. Synthetic data only.
"""

import json
from uuid import uuid4

import httpx
import pytest
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import (
    InMemorySpanExporter,
)

from koach.mcp import NOT_OVER_MCP
from koach.services.tools import CATALOG
from koach.telemetry import ScrubbingSpanExporter
from tests.integration import test_auth, test_oauth_flow
from tests.integration.conversations import all_turns
from tests.integration.test_mcp import MCP, _steps
from tests.integration.test_oauth_flow import (
    ORIGIN,
    Client,
    _as_owner,
    code_for,
    connected,
    redeem,
    refresh,
)

_scalar = test_auth._scalar
_sign_in_settings = test_auth._sign_in_settings
sessions = test_auth.sessions
browsers = test_auth.browsers
app = test_oauth_flow.app
token_client = test_oauth_flow.token_client

pytestmark = pytest.mark.anyio

CHALLENGE = (
    f'Bearer resource_metadata="{ORIGIN}/.well-known/oauth-protected-resource",'
    ' scope="mcp"'
)


@pytest.fixture
async def agents(app):
    opened: list[MCP] = []

    def open_agent(token: str | None) -> MCP:
        opened.append(MCP(app, token))
        return opened[-1]

    async with app.state.mcp.serving():
        yield open_agent
    for agent in opened:
        await agent.client.aclose()


async def test_mcp_without_a_credential_is_401_naming_the_resource_metadata(
    agents,
):
    missing = await agents(None).request("tools/list")
    assert missing.status_code == 401
    assert missing.headers["www-authenticate"] == CHALLENGE
    unknown = await agents("synthetic-unknown").request("tools/list")
    assert unknown.status_code == 401
    assert unknown.headers["www-authenticate"] == CHALLENGE + ', error="invalid_token"'
    assert unknown.headers["cache-control"] == "no-store"


async def test_a_connection_records_as_its_row_with_its_name_and_audit(
    browsers, token_client, agents, owner_engine
):
    browser, _, tokens = await connected(browsers, token_client)
    agent = agents(tokens["access_token"])
    tools = await agent.tools()
    assert {t["name"] for t in tools} == set(CATALOG) - NOT_OVER_MCP
    [connection] = (await browser.koach.get("/api/api-keys")).json()["connections"]

    entry_id = uuid4()
    recorded = await agent.call("record_entry", _steps(entry_id))
    assert recorded["isError"] is False, recorded
    entry = (await browser.koach.get(f"/api/entries/{entry_id}")).json()
    assert (entry["source"], entry["agent_id"], entry["agent_name"]) == (
        "agent",
        connection["id"],
        "Claude",
    )
    assert entry["measurement"]["value"] == "8123"
    assert (
        await _scalar(
            owner_engine,
            "SELECT count(*) FROM audit_log WHERE table_name = 'entries'"
            " AND source = 'agent' AND interface = 'mcp' AND agent_id = :k",
            k=connection["id"],
        )
        == 1
    )
    # Its call sits on its own hourly Turn, named for it, as a key's does.
    turns = await all_turns(browser.koach)
    [turn] = [t for t in turns if t["agent_id"] == connection["id"]]
    assert turn["agent_name"] == "Claude"


async def test_read_only_refuses_a_connections_write(
    browsers, token_client, agents, owner_engine
):
    browser, _, tokens = await connected(browsers, token_client)
    mode = await browser.koach.put(
        "/api/agent-mode/external", json={"external_agent_mode": "read_only"}
    )
    assert mode.status_code == 200
    agent = agents(tokens["access_token"])
    refused = await agent.call("record_entry", _steps(uuid4()))
    assert refused["isError"] is True
    assert refused["content"][0]["text"].startswith("agent_mode_read_only:")
    assert await _scalar(owner_engine, "SELECT count(*) FROM entries") == 0
    assert (await agent.call("read_profile", {}))["isError"] is False


async def test_after_refresh_the_old_access_token_stops(browsers, token_client, agents):
    _, client, tokens = await connected(browsers, token_client)
    fresh = (await refresh(token_client, client, tokens["refresh_token"])).json()
    old = await agents(tokens["access_token"]).request("tools/list")
    assert old.status_code == 401
    assert 'error="invalid_token"' in old.headers["www-authenticate"]
    assert (
        await agents(fresh["access_token"]).request("tools/list")
    ).status_code == 200


async def test_an_expired_access_token_is_401(
    browsers, token_client, agents, owner_engine
):
    _, _, tokens = await connected(browsers, token_client)
    await _as_owner(
        owner_engine, "UPDATE api_keys SET expires_at = now() - interval '1 second'"
    )
    assert (
        await agents(tokens["access_token"]).request("tools/list")
    ).status_code == 401


async def test_disconnect_stops_access_at_once(browsers, token_client, agents):
    browser, _, tokens = await connected(browsers, token_client)
    agent = agents(tokens["access_token"])
    assert (await agent.request("tools/list")).status_code == 200
    [connection] = (await browser.koach.get("/api/api-keys")).json()["connections"]
    await browser.koach.delete(f"/api/api-keys/{connection['id']}")
    assert (await agent.request("tools/list")).status_code == 401


async def test_an_address_off_the_allowlist_stops_the_next_call(
    browsers, token_client, agents, monkeypatch
):
    _, _, tokens = await connected(browsers, token_client)
    agent = agents(tokens["access_token"])
    assert (await agent.request("tools/list")).status_code == 200
    monkeypatch.setattr(test_auth.settings, "sign_up_allowlist", "grace@example.test")
    assert (await agent.request("tools/list")).status_code == 401


async def test_an_access_token_is_refused_at_api_and_from_a_browser(
    browsers, token_client, agents, app
):
    _, _, tokens = await connected(browsers, token_client)
    bearer = {"Authorization": f"Bearer {tokens['access_token']}"}
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url=ORIGIN
    ) as api:
        for path in ("/api/profile", "/api/api-keys", "/api/auth/me"):
            refused = await api.get(path, headers=bearer)
            assert refused.status_code == 403, path
            assert refused.json()["error"]["code"] == "browser_session_required"
    browsered = await agents(tokens["access_token"]).request(
        "tools/list", headers={"Origin": ORIGIN}
    )
    assert browsered.status_code == 403


async def test_no_span_holds_a_code_verifier_or_token(
    browsers, app, app_engine, agents, token_client
):
    """The whole flow and an MCP write, traced: no secret in any span (8.2)."""
    exported, raw = InMemorySpanExporter(), InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(ScrubbingSpanExporter(exported)))
    # Unscrubbed, to show the authorize URL was there for the scrubber.
    provider.add_span_processor(SimpleSpanProcessor(raw))
    FastAPIInstrumentor.instrument_app(app, tracer_provider=provider)
    sqlalchemy = SQLAlchemyInstrumentor()
    sqlalchemy.instrument(engine=app_engine.sync_engine, tracer_provider=provider)
    try:
        browser = browsers()
        await browser.sign_in("ada")
        client = Client()
        code = await code_for(browser, client)
        tokens = (await redeem(token_client, client, code)).json()
        fresh = (await refresh(token_client, client, tokens["refresh_token"])).json()
        agent = agents(fresh["access_token"])
        assert (await agent.call("record_entry", _steps(uuid4())))["isError"] is False
    finally:
        sqlalchemy.uninstrument()
        FastAPIInstrumentor.uninstrument_app(app)

    def dumped(spans) -> str:
        return json.dumps(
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

    spans = exported.get_finished_spans()
    assert any("/oauth/token" in s.name for s in spans)
    assert any("/oauth/authorize" in s.name for s in spans)
    assert client.state in dumped(raw.get_finished_spans())
    traced = dumped(spans)
    for secret in (
        code,
        client.verifier,
        client.state,
        tokens["access_token"],
        tokens["refresh_token"],
        fresh["access_token"],
        fresh["refresh_token"],
    ):
        assert secret not in traced
