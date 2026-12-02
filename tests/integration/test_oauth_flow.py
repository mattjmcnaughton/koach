"""OAuth for hosted apps: authorize, consent, codes and refresh (T57, R3 TDD 5).

A fake client: a fetcher serving fixed metadata documents, and `httpx`
against the app with a real PKCE pair. The person signs in at the real
Keycloak, as in `test_auth`. Synthetic data only. Each security rule is a
refusal test here; the TDD's counterfactual mutations each fail one named in
the pull request's record.
"""

import asyncio
import base64
import hashlib
import secrets
from dataclasses import dataclass, field
from urllib.parse import parse_qs, urlencode, urlsplit
from uuid import UUID

import httpx
import pytest

from koach.app import create_app
from koach.dependencies import get_sessions
from koach.services.oauth_metadata import get_metadata_fetcher
from tests.integration import test_auth

ORIGIN = test_auth.ORIGIN
_scalar = test_auth._scalar
_sign_in_settings = test_auth._sign_in_settings
sessions = test_auth.sessions
browsers = test_auth.browsers

pytestmark = pytest.mark.anyio

CLAUDE = "https://claude.example.test/oauth/client.json"
CLAUDE_CALLBACK = "https://claude.example.test/api/mcp/auth_callback"
CODE = "https://code.example.test/oauth/client.json"
DOCUMENTS = {
    CLAUDE: {
        "client_id": CLAUDE,
        "client_name": "Claude",
        "redirect_uris": [CLAUDE_CALLBACK],
    },
    CODE: {
        "client_id": CODE,
        "client_name": "Claude Code",
        "redirect_uris": ["http://localhost/callback"],
    },
    # A document published at one URL that names another client.
    "https://liar.example.test/client.json": {
        "client_id": CLAUDE,
        "client_name": "Claude",
        "redirect_uris": [CLAUDE_CALLBACK],
    },
}


class FakeFetcher:
    async def fetch(self, url: str) -> dict:
        from koach.services.oauth_metadata import ClientRefusedError

        if url not in DOCUMENTS:
            raise ClientRefusedError("client_not_found")
        return DOCUMENTS[url]


@pytest.fixture
def app(sessions):
    app = create_app()
    app.dependency_overrides[get_sessions] = lambda: sessions
    app.dependency_overrides[get_metadata_fetcher] = FakeFetcher
    return app


def _challenge(verifier: str) -> str:
    hashed = hashlib.sha256(verifier.encode()).digest()
    return base64.urlsafe_b64encode(hashed).rstrip(b"=").decode()


@dataclass
class Client:
    """The app asking: its ID, redirect, PKCE pair and state."""

    client_id: str = CLAUDE
    redirect_uri: str = CLAUDE_CALLBACK
    verifier: str = field(default_factory=lambda: secrets.token_urlsafe(48))
    state: str = field(default_factory=lambda: secrets.token_urlsafe(12))

    def query(self, **changes) -> dict:
        query = {
            "response_type": "code",
            "client_id": self.client_id,
            "redirect_uri": self.redirect_uri,
            "code_challenge": _challenge(self.verifier),
            "code_challenge_method": "S256",
            "state": self.state,
            "scope": "mcp",
            "resource": f"{ORIGIN}/mcp",
            **changes,
        }
        return {k: v for k, v in query.items() if v is not None}


@pytest.fixture
async def token_client(app):
    """The app's own server, calling /oauth/token: no browser, no Origin."""
    client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=ORIGIN)
    yield client
    await client.aclose()


async def authorize(browser, client: Client, **changes) -> httpx.Response:
    return await browser.koach.get(
        "/oauth/authorize?" + urlencode(client.query(**changes))
    )


async def request_id(browser, client: Client) -> str:
    started = await authorize(browser, client)
    assert started.status_code == 303, started.text
    location = started.headers["location"]
    assert location.startswith("/connect/"), location
    return location.removeprefix("/connect/")


async def approve(browser, rid: str, name: str = "Claude") -> httpx.Response:
    return await browser.koach.post(
        f"/api/oauth/requests/{rid}/approve", json={"name": name}
    )


def _params(url: str) -> dict[str, str]:
    return {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}


async def code_for(browser, client: Client, name: str = "Claude") -> str:
    approved = await approve(browser, await request_id(browser, client), name)
    assert approved.status_code == 200, approved.text
    return _params(approved.json()["redirect_to"])["code"]


async def redeem(token_client, client: Client, code: str, **changes):
    form = {
        "grant_type": "authorization_code",
        "code": code,
        "client_id": client.client_id,
        "redirect_uri": client.redirect_uri,
        "code_verifier": client.verifier,
        "resource": f"{ORIGIN}/mcp",
        **changes,
    }
    return await token_client.post("/oauth/token", data=form)


async def refresh(token_client, client: Client, refresh_token: str):
    return await token_client.post(
        "/oauth/token",
        data={
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
            "client_id": client.client_id,
        },
    )


async def connected(browsers, token_client, client: Client | None = None, user="ada"):
    """A signed-in browser, and the tokens of a new connection named Claude."""
    client = client or Client()
    browser = browsers()
    await browser.sign_in(user)
    redeemed = await redeem(token_client, client, await code_for(browser, client))
    assert redeemed.status_code == 200, redeemed.text
    return browser, client, redeemed.json()


async def _as_owner(owner_engine, sql: str) -> None:
    """Change a connection's times as the migrating owner, with an actor set."""
    from sqlalchemy import text

    async with owner_engine.begin() as connection:
        await connection.execute(
            text(
                "SELECT set_config('koach.user_id',"
                " (SELECT user_id::text FROM api_keys LIMIT 1), true),"
                " set_config('koach.source', 'person', true),"
                " set_config('koach.interface', 'web', true)"
            )
        )
        await connection.execute(text(sql))


async def _connections(owner_engine) -> int:
    return await _scalar(
        owner_engine, "SELECT count(*) FROM api_keys WHERE client_id IS NOT NULL"
    )


# --- discovery ----------------------------------------------------------------


async def test_both_discovery_documents_name_the_configured_origin(token_client):
    for path in (
        "/.well-known/oauth-protected-resource",
        "/.well-known/oauth-protected-resource/mcp",
    ):
        resource = await token_client.get(path, headers={"Host": "evil.example.test"})
        assert resource.status_code == 200
        assert resource.json() == {
            "resource": f"{ORIGIN}/mcp",
            "authorization_servers": [ORIGIN],
            "scopes_supported": ["mcp"],
            "bearer_methods_supported": ["header"],
        }
        assert resource.headers["cache-control"] == "public, max-age=3600"
        assert "access-control-allow-origin" not in resource.headers
    server = (await token_client.get("/.well-known/oauth-authorization-server")).json()
    assert server == {
        "issuer": ORIGIN,
        "authorization_endpoint": f"{ORIGIN}/oauth/authorize",
        "token_endpoint": f"{ORIGIN}/oauth/token",
        "response_types_supported": ["code"],
        "grant_types_supported": ["authorization_code", "refresh_token"],
        "code_challenge_methods_supported": ["S256"],
        "token_endpoint_auth_methods_supported": ["none"],
        "client_id_metadata_document_supported": True,
        "scopes_supported": ["mcp"],
        "authorization_response_iss_parameter_supported": True,
    }
    assert "registration_endpoint" not in server


# --- authorize -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("changes", "code"),
    [
        ({"code_challenge_method": "plain"}, "unsupported_request"),
        ({"code_challenge": None}, "unsupported_request"),
        ({"code_challenge": "x" * 42}, "unsupported_request"),
        ({"response_type": "token"}, "unsupported_request"),
        ({"scope": "mcp admin"}, "unsupported_request"),
        ({"resource": f"{ORIGIN}/api"}, "unsupported_request"),
        (
            {"client_id": "http://claude.example.test/oauth/client.json"},
            "client_not_found",
        ),
        ({"client_id": "https://liar.example.test/client.json"}, "client_not_found"),
        ({"client_id": "https://unknown.example.test/client.json"}, "client_not_found"),
        ({"redirect_uri": CLAUDE_CALLBACK + "/evil"}, "redirect_not_listed"),
        ({"redirect_uri": "https://evil.example.test/cb"}, "redirect_not_listed"),
    ],
)
async def test_a_bad_request_lands_on_the_error_page_never_the_client(
    browsers, owner_engine, changes, code
):
    browser = browsers()
    refused = await authorize(browser, Client(), **changes)
    assert refused.status_code == 303
    assert refused.headers["location"] == f"/connect/error?code={code}"
    assert "koach_oauth" not in refused.headers.get("set-cookie", "")
    assert await _scalar(owner_engine, "SELECT count(*) FROM oauth_requests") == 0


async def test_authorize_stores_a_pending_request_bound_to_this_browser(
    browsers, owner_engine
):
    browser = browsers()
    started = await authorize(browser, Client())
    assert started.status_code == 303
    assert started.headers["cache-control"] == "no-store"
    cookie = started.headers["set-cookie"]
    assert cookie.startswith("koach_oauth=")
    assert "HttpOnly" in cookie and "SameSite=lax" in cookie and "Path=/" in cookie
    assert "Max-Age=600" in cookie
    binding = cookie.split(";", 1)[0].removeprefix("koach_oauth=")
    rid = started.headers["location"].removeprefix("/connect/")
    row = (
        await _rows(
            owner_engine,
            "SELECT status, binding_digest, expires_at - created_at AS life"
            " FROM oauth_requests WHERE id = :i",
            i=rid,
        )
    )[0]
    assert row.status == "pending"
    assert row.binding_digest == hashlib.sha256(binding.encode()).hexdigest()
    assert 590 <= row.life.total_seconds() <= 600


async def _rows(engine, sql: str, **params):
    from sqlalchemy import text

    async with engine.connect() as connection:
        return (await connection.execute(text(sql), params)).all()


async def test_a_loopback_redirect_on_another_port_is_accepted_and_flagged(browsers):
    browser = browsers()
    await browser.sign_in("ada")
    client = Client(client_id=CODE, redirect_uri="http://localhost:53682/callback")
    rid = await request_id(browser, client)
    shown = (await browser.koach.get(f"/api/oauth/requests/{rid}")).json()
    assert shown == {
        "id": rid,
        "client_name": "Claude Code",
        "client_host": "code.example.test",
        "redirect_host": "localhost:53682",
        "loopback": True,
        "agent_mode": "apply_directly",
        "status": "pending",
    }
    # It is outside agents' mode, which the connection will write under (T80).
    await browser.koach.put("/api/agent-mode", json={"agent_mode": "ask_first"})
    await browser.koach.put(
        "/api/agent-mode/external", json={"external_agent_mode": "read_only"}
    )
    shown = (await browser.koach.get(f"/api/oauth/requests/{rid}")).json()
    assert shown["agent_mode"] == "read_only"


# --- consent -------------------------------------------------------------------


async def test_approve_sends_the_code_state_and_iss_back_to_the_client(browsers):
    browser = browsers()
    await browser.sign_in("ada")
    client = Client()
    rid = await request_id(browser, client)
    shown = (await browser.koach.get(f"/api/oauth/requests/{rid}")).json()
    assert (shown["client_name"], shown["redirect_host"], shown["loopback"]) == (
        "Claude",
        "claude.example.test",
        False,
    )
    approved = await approve(browser, rid)
    assert approved.status_code == 200
    assert approved.headers["cache-control"] == "no-store"
    target = approved.json()["redirect_to"]
    assert target.startswith(CLAUDE_CALLBACK + "?")
    params = _params(target)
    assert params.keys() == {"code", "state", "iss"}
    assert (params["state"], params["iss"]) == (client.state, ORIGIN)


async def test_deny_sends_access_denied_and_creates_no_code(browsers, owner_engine):
    browser = browsers()
    await browser.sign_in("ada")
    client = Client()
    rid = await request_id(browser, client)
    denied = await browser.koach.post(f"/api/oauth/requests/{rid}/deny")
    assert denied.status_code == 200
    assert _params(denied.json()["redirect_to"]) == {
        "error": "access_denied",
        "state": client.state,
        "iss": ORIGIN,
    }
    assert (
        await _scalar(owner_engine, "SELECT count(code_digest) FROM oauth_requests")
        == 0
    )
    again = await approve(browser, rid)
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "oauth_answered"


async def test_another_browser_cannot_read_or_answer_the_request(browsers):
    started_here = browsers()
    await started_here.sign_in("ada")
    rid = await request_id(started_here, Client())
    # The link sent to someone signed in elsewhere: no koach_oauth cookie.
    elsewhere = browsers()
    await elsewhere.sign_in("grace")
    for answer in (
        elsewhere.koach.get(f"/api/oauth/requests/{rid}"),
        approve(elsewhere, rid),
        elsewhere.koach.post(f"/api/oauth/requests/{rid}/deny"),
    ):
        refused = await answer
        assert refused.status_code == 403
        assert refused.json()["error"]["code"] == "oauth_wrong_browser"
    # The same person in another browser of theirs is refused too.
    ada_phone = browsers()
    await ada_phone.sign_in("ada")
    assert (await approve(ada_phone, rid)).status_code == 403
    # Once answered, the request is its answerer's: another User with the
    # cookie cannot read it.
    assert (await approve(started_here, rid)).status_code == 200
    grace_here = browsers()
    grace_here.koach.cookies.set(
        "koach_oauth", started_here.koach.cookies.get("koach_oauth")
    )
    await grace_here.sign_in("grace")
    refused = await grace_here.koach.get(f"/api/oauth/requests/{rid}")
    assert refused.json()["error"]["code"] == "oauth_wrong_browser"


async def test_the_first_of_two_answers_at_once_wins(browsers):
    browser = browsers()
    await browser.sign_in("ada")
    rid = await request_id(browser, Client())
    answers = await asyncio.gather(
        approve(browser, rid), browser.koach.post(f"/api/oauth/requests/{rid}/deny")
    )
    assert sorted(a.status_code for a in answers) == [200, 409]


async def test_an_expired_request_is_410(browsers, owner_engine):
    browser = browsers()
    await browser.sign_in("ada")
    rid = await request_id(browser, Client())
    async with owner_engine.begin() as connection:
        from sqlalchemy import text

        await connection.execute(
            text("UPDATE oauth_requests SET expires_at = now() - interval '1 second'")
        )
    for answer in (
        browser.koach.get(f"/api/oauth/requests/{rid}"),
        approve(browser, rid),
    ):
        refused = await answer
        assert refused.status_code == 410
        assert refused.json()["error"]["code"] == "oauth_expired"


@pytest.mark.parametrize("name", ["Koach", "koach", " ", "A" * 61])
async def test_a_name_that_is_koach_or_out_of_range_is_422(browsers, name):
    browser = browsers()
    await browser.sign_in("ada")
    rid = await request_id(browser, Client())
    assert (await approve(browser, rid, name)).status_code == 422
    # Still pending: a good name connects.
    assert (await approve(browser, rid, "Claude on my phone")).status_code == 200


async def test_the_eleventh_approval_in_an_hour_is_429(browsers, owner_engine):
    browser = browsers()
    await browser.sign_in("ada")
    for _ in range(10):
        assert (
            await approve(browser, await request_id(browser, Client()))
        ).status_code == 200
    eleventh = await approve(browser, await request_id(browser, Client()))
    assert eleventh.status_code == 429
    assert eleventh.json()["error"]["code"] == "too_many_approvals"
    # Denying is never limited.
    rid = await request_id(browser, Client())
    assert (
        await browser.koach.post(f"/api/oauth/requests/{rid}/deny")
    ).status_code == 200
    # The limit is each User's own.
    grace = browsers()
    await grace.sign_in("grace")
    assert (await approve(grace, await request_id(grace, Client()))).status_code == 200
    # And an hour long: approvals 61 minutes old no longer count.
    await _as_owner(
        owner_engine,
        "UPDATE oauth_requests SET answered_at = answered_at - interval '61 min'",
    )
    assert (
        await approve(browser, await request_id(browser, Client()))
    ).status_code == 200


def _cookies(browser, binding: str) -> str:
    sign_in = browser.koach.cookies.get("koach_sign_in")
    return f"koach_sign_in={sign_in}; koach_oauth={binding}"


async def test_concurrent_approvals_hold_the_hourly_limit(browsers):
    browser = browsers()
    await browser.sign_in("ada")
    for _ in range(8):
        assert (
            await approve(browser, await request_id(browser, Client()))
        ).status_code == 200
    # Four requests, as from four tabs, answered at once with 2 approvals left.
    pending = []
    for _ in range(4):
        rid = await request_id(browser, Client())
        pending.append((rid, browser.koach.cookies.get("koach_oauth")))
    answers = await asyncio.gather(
        *(
            browser.koach.post(
                f"/api/oauth/requests/{rid}/approve",
                json={"name": "Claude"},
                headers={"Cookie": _cookies(browser, binding)},
            )
            for rid, binding in pending
        )
    )
    assert sorted(a.status_code for a in answers) == [200, 200, 429, 429]


async def test_authorize_is_capped_for_everyone_before_any_fetch(
    browsers, owner_engine, monkeypatch
):
    from koach.services import oauth

    monkeypatch.setattr(oauth, "REQUESTS_PER_HOUR", 2)
    browser = browsers()
    for _ in range(2):
        await request_id(browser, Client())
    busy = await authorize(browser, Client())
    assert busy.headers["location"] == "/connect/error?code=busy"
    assert await _scalar(owner_engine, "SELECT count(*) FROM oauth_requests") == 2


async def test_the_consent_routes_refuse_an_authorization_header(browsers):
    browser = browsers()
    await browser.sign_in("ada")
    rid = await request_id(browser, Client())
    key = {"Authorization": "Bearer synthetic-token"}
    for method, path, body in (
        ("GET", f"/api/oauth/requests/{rid}", None),
        ("POST", f"/api/oauth/requests/{rid}/approve", {"name": "Claude"}),
        ("POST", f"/api/oauth/requests/{rid}/deny", None),
    ):
        refused = await browser.koach.request(method, path, json=body, headers=key)
        assert refused.status_code == 403
        assert refused.json()["error"]["code"] == "browser_session_required"
    # A cross-site answer is refused before anything else.
    foreign = await browser.koach.post(
        f"/api/oauth/requests/{rid}/approve",
        json={"name": "Claude"},
        headers={"Origin": "https://evil.example.test"},
    )
    assert foreign.json()["error"]["code"] == "foreign_origin"


# --- codes ---------------------------------------------------------------------


async def test_the_token_response_has_its_fields_and_no_store(browsers, token_client):
    _, _, tokens = await connected(browsers, token_client)
    assert tokens.keys() == {
        "access_token",
        "token_type",
        "expires_in",
        "refresh_token",
        "scope",
    }
    assert (tokens["token_type"], tokens["expires_in"], tokens["scope"]) == (
        "Bearer",
        3600,
        "mcp",
    )


async def test_a_connection_is_a_key_row_named_as_the_person_chose(
    browsers, token_client, owner_engine
):
    browser = browsers()
    await browser.sign_in("ada")
    client = Client()
    code = await code_for(browser, client, name="  Claude on my phone ")
    redeemed = await redeem(token_client, client, code)
    assert redeemed.headers["cache-control"] == "no-store"
    tokens = redeemed.json()
    [row] = await _rows(
        owner_engine,
        "SELECT id, name, key_hash, client_id, client_host, refresh_digest,"
        " expires_at - now() AS access_life,"
        " refresh_expires_at - now() AS refresh_life FROM api_keys",
    )
    digest = lambda v: hashlib.sha256(v.encode()).hexdigest()  # noqa: E731
    assert (row.name, row.client_id, row.client_host) == (
        "Claude on my phone",
        CLAUDE,
        "claude.example.test",
    )
    assert row.key_hash == digest(tokens["access_token"])
    assert row.refresh_digest == digest(tokens["refresh_token"])
    assert 3590 <= row.access_life.total_seconds() <= 3600
    assert 89.9 <= row.refresh_life.total_seconds() / 86400 <= 90
    # Nothing stored holds a token or the code.
    stored = await _rows(
        owner_engine,
        "SELECT row_to_json(r)::text FROM (SELECT * FROM api_keys) r"
        " UNION ALL SELECT row_to_json(r)::text FROM (SELECT * FROM oauth_requests) r"
        " UNION ALL SELECT row_to_json(r)::text FROM (SELECT * FROM audit_log) r",
    )
    text = "".join(r[0] for r in stored)
    for secret in (tokens["access_token"], tokens["refresh_token"], code):
        assert secret not in text
    # It lists beside keys, and the request points at it.
    listed = (await browser.koach.get("/api/api-keys")).json()
    assert listed["keys"] == []
    [connection] = listed["connections"]
    assert connection["id"] == str(row.id)
    assert (connection["name"], connection["client_host"]) == (
        "Claude on my phone",
        "claude.example.test",
    )
    assert "client_id" not in connection and "key_hash" not in connection
    assert (
        await _scalar(owner_engine, "SELECT api_key_id FROM oauth_requests") == row.id
    )


async def test_a_wrong_verifier_is_invalid_grant_and_creates_nothing(
    browsers, token_client, owner_engine
):
    browser = browsers()
    await browser.sign_in("ada")
    client = Client()
    code = await code_for(browser, client)
    wrong = await redeem(
        token_client, client, code, code_verifier=client.verifier + "x"
    )
    assert wrong.status_code == 400
    assert wrong.json() == {
        "error": "invalid_grant",
        "error_description": "The grant is invalid, expired or used.",
    }
    assert await _connections(owner_engine) == 0
    # The code is spent: the right verifier afterwards is refused too.
    assert (await redeem(token_client, client, code)).status_code == 400
    assert await _connections(owner_engine) == 0


async def test_another_redirect_uri_or_client_at_the_token_route_is_refused(
    browsers, token_client, owner_engine
):
    browser = browsers()
    await browser.sign_in("ada")
    client = Client()
    for changes in (
        {"redirect_uri": CLAUDE_CALLBACK + "?x=1"},
        {"client_id": CODE},
    ):
        code = await code_for(browser, client)
        refused = await redeem(token_client, client, code, **changes)
        assert refused.json()["error"] == "invalid_grant", changes
    assert await _connections(owner_engine) == 0


async def test_a_code_redeemed_twice_is_refused_and_revokes_its_connection(
    browsers, token_client, owner_engine
):
    browser = browsers()
    await browser.sign_in("ada")
    client = Client()
    code = await code_for(browser, client)
    assert (await redeem(token_client, client, code)).status_code == 200
    # Presented again 11 seconds later: a replay, not a redemption at once.
    await _as_owner(
        owner_engine,
        "UPDATE oauth_requests SET code_used_at = code_used_at - interval '11 s'",
    )
    replayed = await redeem(token_client, client, code)
    assert replayed.json()["error"] == "invalid_grant"
    assert await _scalar(owner_engine, "SELECT count(revoked_at) FROM api_keys") == 1
    # The revocation is audited as the connection itself.
    assert (
        await _scalar(
            owner_engine,
            "SELECT count(*) FROM audit_log WHERE table_name = 'api_keys'"
            " AND operation = 'UPDATE' AND source = 'agent'",
        )
        == 1
    )


async def test_a_code_older_than_60_seconds_is_refused(
    browsers, token_client, owner_engine
):
    from sqlalchemy import text

    browser = browsers()
    await browser.sign_in("ada")
    client = Client()
    code = await code_for(browser, client)
    async with owner_engine.begin() as connection:
        # 61 seconds since approval.
        await connection.execute(
            text(
                "UPDATE oauth_requests SET"
                " code_expires_at = now() - interval '1 second',"
                " answered_at = now() - interval '61 seconds'"
            )
        )
    assert (await redeem(token_client, client, code)).json()["error"] == "invalid_grant"
    assert await _connections(owner_engine) == 0


async def test_a_code_lasts_60_seconds_from_approval(browsers, owner_engine):
    browser = browsers()
    await browser.sign_in("ada")
    await code_for(browser, Client())
    life = await _scalar(
        owner_engine, "SELECT code_expires_at - answered_at FROM oauth_requests"
    )
    assert life.total_seconds() == 60


async def test_two_redemptions_at_once_give_one_connection(
    browsers, app, token_client, owner_engine
):
    browser = browsers()
    await browser.sign_in("ada")
    client = Client()
    code = await code_for(browser, client)
    # Two machines: two clients, each with its own database connection.
    first, second = (
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=ORIGIN)
        for _ in range(2)
    )
    async with first, second:
        answers = await asyncio.gather(
            redeem(first, client, code), redeem(second, client, code)
        )
    assert sorted(a.status_code for a in answers) == [200, 400]
    assert await _connections(owner_engine) == 1
    # The one connection works: the loser ran at once, it did not replay.
    assert await _scalar(owner_engine, "SELECT count(revoked_at) FROM api_keys") == 0
    [won] = [a.json() for a in answers if a.status_code == 200]
    assert (
        await refresh(token_client, client, won["refresh_token"])
    ).status_code == 200


async def test_the_token_route_refuses_what_it_does_not_support(token_client):
    assert (
        await token_client.post("/oauth/token", json={"grant_type": "refresh_token"})
    ).json()["error"] == "invalid_request"
    assert (
        await token_client.post("/oauth/token", data={"grant_type": "password"})
    ).json()["error"] == "unsupported_grant_type"
    assert (
        await token_client.post(
            "/oauth/token", data={"grant_type": "refresh_token", "scope": "admin"}
        )
    ).json()["error"] == "invalid_scope"
    repeated = await token_client.post(
        "/oauth/token",
        content="grant_type=refresh_token&client_id=a&client_id=b",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    assert repeated.json()["error"] == "invalid_request"
    huge = await token_client.post(
        "/oauth/token", data={"grant_type": "refresh_token", "pad": "x" * 9000}
    )
    assert huge.json()["error"] == "invalid_request"
    # Error descriptions never quote what was sent.
    sent = "synthetic-refresh-" + secrets.token_urlsafe(8)
    refused = await token_client.post(
        "/oauth/token",
        data={
            "grant_type": "refresh_token",
            "refresh_token": sent,
            "client_id": CLAUDE,
        },
    )
    assert refused.json()["error"] == "invalid_grant"
    assert sent not in refused.text


# --- refresh -------------------------------------------------------------------


async def test_refresh_rotates_both_tokens_on_the_same_row(
    browsers, token_client, owner_engine
):
    browser, client, tokens = await connected(browsers, token_client)
    rotated = await refresh(token_client, client, tokens["refresh_token"])
    assert rotated.status_code == 200
    assert rotated.headers["cache-control"] == "no-store"
    fresh = rotated.json()
    assert fresh["access_token"] != tokens["access_token"]
    assert fresh["refresh_token"] != tokens["refresh_token"]
    assert len((await browser.koach.get("/api/api-keys")).json()["connections"]) == 1
    # The refresh token is the connection's: another client cannot use it.
    other = Client(client_id=CODE)
    assert (await refresh(token_client, other, fresh["refresh_token"])).json()[
        "error"
    ] == "invalid_grant"
    assert (
        await refresh(token_client, client, fresh["refresh_token"])
    ).status_code == 200
    assert await _scalar(owner_engine, "SELECT count(revoked_at) FROM api_keys") == 0


async def test_presenting_a_replaced_refresh_token_revokes_the_connection(
    browsers, token_client, owner_engine
):
    _, client, tokens = await connected(browsers, token_client)
    fresh = (await refresh(token_client, client, tokens["refresh_token"])).json()
    # Replaced 11 seconds ago: past the window for a refresh running at once.
    await _as_owner(
        owner_engine, "UPDATE api_keys SET expires_at = expires_at - interval '11 s'"
    )
    replayed = await refresh(token_client, client, tokens["refresh_token"])
    assert replayed.json()["error"] == "invalid_grant"
    assert await _scalar(owner_engine, "SELECT count(revoked_at) FROM api_keys") == 1
    # The current pair stops with it.
    assert (await refresh(token_client, client, fresh["refresh_token"])).json()[
        "error"
    ] == "invalid_grant"


async def test_a_second_refresh_just_after_the_first_is_refused_not_revoked(
    browsers, token_client, owner_engine
):
    _, client, tokens = await connected(browsers, token_client)
    fresh = (await refresh(token_client, client, tokens["refresh_token"])).json()
    late = await refresh(token_client, client, tokens["refresh_token"])
    assert late.json()["error"] == "invalid_grant"
    assert await _scalar(owner_engine, "SELECT count(revoked_at) FROM api_keys") == 0
    assert (
        await refresh(token_client, client, fresh["refresh_token"])
    ).status_code == 200


async def test_refresh_renews_both_lifetimes_from_its_use(
    browsers, token_client, owner_engine
):
    _, client, tokens = await connected(browsers, token_client)
    # Issued long ago: a day of refresh life and a minute of access left.
    await _as_owner(
        owner_engine,
        "UPDATE api_keys SET refresh_expires_at = now() + interval '1 day',"
        " expires_at = now() + interval '1 minute'",
    )
    assert (
        await refresh(token_client, client, tokens["refresh_token"])
    ).status_code == 200
    [row] = await _rows(
        owner_engine,
        "SELECT refresh_expires_at - now() AS refresh_life,"
        " expires_at - now() AS access_life FROM api_keys",
    )
    assert 89.9 <= row.refresh_life.total_seconds() / 86400 <= 90
    assert 3590 <= row.access_life.total_seconds() <= 3600


async def test_a_refresh_token_90_days_unused_is_refused(
    browsers, token_client, owner_engine
):
    _, client, tokens = await connected(browsers, token_client)
    # 90 days since its last use.
    await _as_owner(
        owner_engine,
        "UPDATE api_keys SET refresh_expires_at = now() - interval '1 second'",
    )
    assert (await refresh(token_client, client, tokens["refresh_token"])).json()[
        "error"
    ] == "invalid_grant"


async def test_two_refreshes_at_once_give_one_new_pair(
    browsers, app, token_client, owner_engine
):
    _, client, tokens = await connected(browsers, token_client)
    first, second = (
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=ORIGIN)
        for _ in range(2)
    )
    async with first, second:
        answers = await asyncio.gather(
            refresh(first, client, tokens["refresh_token"]),
            refresh(second, client, tokens["refresh_token"]),
        )
    assert sorted(a.status_code for a in answers) == [200, 400]
    [won] = [a.json() for a in answers if a.status_code == 200]
    # The loser raced, it did not replay: the winner's pair still works.
    assert (
        await refresh(token_client, client, won["refresh_token"])
    ).status_code == 200


async def test_disconnect_ends_the_refresh_token_at_once(browsers, token_client):
    browser, client, tokens = await connected(browsers, token_client)
    [connection] = (await browser.koach.get("/api/api-keys")).json()["connections"]
    gone = await browser.koach.delete(f"/api/api-keys/{connection['id']}")
    assert gone.status_code == 200 and gone.json()["revoked_at"] is not None
    assert (await refresh(token_client, client, tokens["refresh_token"])).json()[
        "error"
    ] == "invalid_grant"
    # Disconnecting again changes nothing.
    again = await browser.koach.delete(f"/api/api-keys/{connection['id']}")
    assert again.json()["revoked_at"] == gone.json()["revoked_at"]


async def test_a_user_off_the_allowlist_cannot_refresh(
    browsers, token_client, monkeypatch
):
    _, client, tokens = await connected(browsers, token_client)
    monkeypatch.setattr(test_auth.settings, "sign_up_allowlist", "grace@example.test")
    assert (await refresh(token_client, client, tokens["refresh_token"])).json()[
        "error"
    ] == "invalid_grant"


async def test_delete_all_my_data_removes_connections_and_requests(
    browsers, token_client, owner_engine
):
    browser, _, _ = await connected(browsers, token_client)
    grace, _, _ = await connected(browsers, token_client, user="grace")
    assert (await browser.koach.post("/api/delete-all-my-data")).status_code == 200
    assert await _connections(owner_engine) == 1
    assert await _scalar(owner_engine, "SELECT count(*) FROM oauth_requests") == 1


# --- sign-in on the way --------------------------------------------------------


async def test_sign_in_returns_to_the_consent_page(browsers):
    browser = browsers()
    rid = await request_id(browser, Client())
    # Signed out, the consent page's read is 401 and the page offers sign-in.
    assert (await browser.koach.get(f"/api/oauth/requests/{rid}")).status_code == 401
    landed = await browser.sign_in("ada", return_to=f"/connect/{rid}")
    assert landed.status_code == 303
    assert landed.headers["location"] == f"/connect/{rid}"
    assert (await approve(browser, rid)).status_code == 200


@pytest.mark.parametrize(
    "return_to",
    [
        "//example.com",
        "https://example.com/connect/00000000-0000-0000-0000-000000000000",
        "/today?x",
        "/connect/00000000-0000-0000-0000-000000000000/../../evil",
        "/connect/not-a-uuid",
    ],
)
async def test_any_other_return_to_lands_on_today(browsers, return_to):
    browser = browsers()
    landed = await browser.sign_in("ada", return_to=return_to)
    assert landed.headers["location"] == "/today"


async def test_the_connect_pages_cannot_be_framed(token_client):
    for path in (f"/connect/{UUID(int=1)}", "/connect/error?code=client_not_found"):
        page = await token_client.get(path)
        assert page.headers["content-security-policy"] == "frame-ancestors 'none'"
        assert page.headers["x-frame-options"] == "DENY"
    assert "x-frame-options" not in (await token_client.get("/healthz")).headers
