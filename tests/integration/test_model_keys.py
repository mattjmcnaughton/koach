"""Model keys (T19a, ADR 0007), against a fake OpenRouter and a real Keycloak.

The fake stands in for OpenRouter's key API: `GET /key` accepts the keys it
knows, and `POST /keys` and `DELETE /keys/{hash}` need the management key. No
test reaches OpenRouter itself.
"""

import argparse
import json
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass, field
from decimal import Decimal
from uuid import UUID, uuid4

import httpx
import pytest
from cryptography.fernet import Fernet
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from koach import model_keys as cli
from koach.app import create_app
from koach.config import settings
from koach.dependencies import get_openrouter, get_sessions
from koach.services import model_keys
from koach.services.auth import ensure_user
from koach.services.delete_user import release_account_resources
from koach.services.openrouter import ModelKeyError, OpenRouterKeys
from koach.services.unit_of_work import Actor, delete_user, unit_of_work
from tests.integration.test_auth import ISSUER, ORIGIN, Browser

pytestmark = pytest.mark.anyio

MANAGEMENT = "sk-or-synthmanage0000"
OWN = "sk-or-synthown01ab12"
OTHER = "sk-or-synthown02cd34"


@dataclass
class FakeOpenRouter:
    """OpenRouter's key API, in memory; `requests` is every call it received."""

    valid: set[str] = field(default_factory=lambda: {OWN, OTHER})
    management: set[str] = field(default_factory=lambda: {MANAGEMENT})
    created: dict[str, str] = field(default_factory=dict)  # hash -> key
    requests: list[httpx.Request] = field(default_factory=list)
    down: bool = False
    on_create: Callable[[], Awaitable[None]] | None = None

    def calls(self, method: str, prefix: str = "") -> list[httpx.Request]:
        return [
            r
            for r in self.requests
            if r.method == method and r.url.path.startswith("/api/v1" + prefix)
        ]

    async def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.down:
            raise httpx.ConnectError("synthetic outage")
        bearer = request.headers["authorization"].removeprefix("Bearer ")
        path = request.url.path.removeprefix("/api/v1")
        if request.method == "GET" and path == "/key":
            if bearer in self.management:
                return httpx.Response(200, json={"data": {"is_management_key": True}})
            if bearer in self.valid or bearer in self.created.values():
                return httpx.Response(200, json={"data": {"usage": 0, "limit": None}})
            return httpx.Response(401, json={"error": {"message": "No auth"}})
        if bearer not in self.management:
            return httpx.Response(401, json={"error": {"message": "No auth"}})
        if request.method == "POST" and path == "/keys":
            key_hash = uuid4().hex
            key = f"sk-or-p{key_hash[:14]}"
            self.created[key_hash] = key
            if self.on_create is not None:
                await self.on_create()
            return httpx.Response(201, json={"key": key, "data": {"hash": key_hash}})
        if request.method == "DELETE" and path.startswith("/keys/"):
            if self.created.pop(path.removeprefix("/keys/"), None) is None:
                return httpx.Response(404, json={"error": {"message": "Not found"}})
            return httpx.Response(200, json={"data": {"success": True}})
        return httpx.Response(404)

    @property
    def client(self) -> OpenRouterKeys:
        return OpenRouterKeys(transport=httpx.MockTransport(self.handle))


@pytest.fixture
def fake() -> FakeOpenRouter:
    return FakeOpenRouter()


@pytest.fixture
def sessions(app_engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(app_engine, expire_on_commit=False)


@pytest.fixture(autouse=True)
def _settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "public_origin", ORIGIN)
    monkeypatch.setattr(settings, "oidc_issuer", ISSUER)
    monkeypatch.setattr(
        settings, "sign_up_allowlist", "ada@example.test,grace@example.test"
    )
    monkeypatch.setattr(
        settings, "model_key_encryption_key", SecretStr(Fernet.generate_key().decode())
    )
    # Off unless a test provisions: then sign-in leaves Users without a key.
    monkeypatch.setattr(settings, "openrouter_management_key", SecretStr(""))


@pytest.fixture
def provisioning(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "openrouter_management_key", SecretStr(MANAGEMENT))


@pytest.fixture
def app(sessions, fake):
    app = create_app()
    app.dependency_overrides[get_sessions] = lambda: sessions
    app.dependency_overrides[get_openrouter] = lambda: fake.client
    return app


@pytest.fixture
async def browsers(app) -> AsyncIterator:
    opened: list[Browser] = []

    def open_browser() -> Browser:
        opened.append(Browser(app))
        return opened[-1]

    yield open_browser
    for browser in opened:
        await browser.aclose()


async def _signed_in(browsers, name: str = "ada") -> tuple[Browser, UUID]:
    browser = browsers()
    assert (await browser.sign_in(name)).status_code == 303
    return browser, UUID((await browser.me()).json()["user_id"])


async def _key(sessions, user_id: UUID) -> str | None:
    key = await model_keys.key_for(sessions, user_id)
    return None if key is None else key.get_secret_value()


async def _rows(engine: AsyncEngine, sql: str, **params) -> list:
    async with engine.connect() as connection:
        return list((await connection.execute(text(sql), params)).all())


async def _everything(engine: AsyncEngine) -> str:
    """Every row of the tables a key could reach, as the owner sees them."""
    parts = []
    for table in ("model_keys", "model_key_secrets", "audit_log", "users"):
        parts += [
            row[0]
            for row in await _rows(engine, f"SELECT to_jsonb(t)::text FROM {table} t")
        ]
    return "\n".join(parts)


# --- provisioning -------------------------------------------------------------


async def test_a_new_user_gets_a_provisioned_key_once(
    provisioning, browsers, fake, sessions, owner_engine
):
    browser, user_id = await _signed_in(browsers)
    [create] = fake.calls("POST", "/keys")
    assert create.headers["authorization"] == f"Bearer {MANAGEMENT}"
    # $10 a month by default, and OpenRouter learns no email.
    assert json.loads(create.content) == {
        "name": f"koach user {user_id}",
        "limit": 10.0,
        "limit_reset": "monthly",
    }
    [key] = fake.created.values()
    shown = await browser.koach.get("/api/model-key")
    assert shown.status_code == 200
    assert shown.headers["cache-control"] == "no-store"
    assert shown.json() == {
        "source": "provisioned",
        "hint": key[-4:],
        "limit_usd": "10.00",
        "limit_reset": "monthly",
    }
    found = await model_keys.key_for(sessions, user_id)
    assert found is not None and found.get_secret_value() == key
    assert key not in await _everything(owner_engine)

    # Signing in again, on another browser, provisions nothing more.
    await browsers().sign_in("ada")
    assert len(fake.calls("POST", "/keys")) == 1


async def test_an_existing_user_without_a_key_gets_one_at_sign_in(
    browsers, fake, monkeypatch
):
    # Signed in before provisioning was on, so no key.
    browser, _ = await _signed_in(browsers)
    assert (await browser.koach.get("/api/model-key")).json()["source"] is None
    assert fake.requests == []
    monkeypatch.setattr(settings, "openrouter_management_key", SecretStr(MANAGEMENT))
    again, _ = await _signed_in(browsers)
    assert (await again.koach.get("/api/model-key")).json()["source"] == "provisioned"


async def test_sign_in_survives_openrouter_being_down(provisioning, browsers, fake):
    fake.down = True
    browser, _ = await _signed_in(browsers)
    assert (await browser.koach.get("/api/model-key")).json()["source"] is None
    # The next sign-in tries again.
    fake.down = False
    await _signed_in(browsers)
    assert (await browser.koach.get("/api/model-key")).json()["source"] == "provisioned"


async def test_a_revoked_key_is_not_replaced_at_the_next_sign_in(
    provisioning, browsers, fake, sessions, owner_engine
):
    browser, user_id = await _signed_in(browsers)
    [key_hash] = fake.created
    assert await model_keys.revoke(sessions, fake.client, "ADA@example.test") == user_id
    [deleted] = fake.calls("DELETE")
    assert deleted.url.path == f"/api/v1/keys/{key_hash}"
    assert fake.created == {}
    assert await model_keys.key_for(sessions, user_id) is None
    assert await _rows(owner_engine, "SELECT * FROM model_key_secrets") == []

    await _signed_in(browsers)
    assert len(fake.calls("POST", "/keys")) == 1
    assert (await browser.koach.get("/api/model-key")).json()["source"] is None
    # Revoking again is refused: there is nothing to revoke.
    with pytest.raises(ModelKeyError, match="no provisioned key"):
        await model_keys.revoke(sessions, fake.client, "ada@example.test")


async def test_a_key_created_while_another_was_stored_is_deleted_again(
    provisioning, browsers, fake, sessions, monkeypatch
):
    browser, user_id = await _signed_in(browsers)
    await model_keys.revoke(sessions, fake.client, "ada@example.test")
    # The operator provisions while the User saves their own key.
    fake.valid.add(OWN)

    async def save_own_meanwhile() -> None:
        fake.on_create = None
        await model_keys.save_own(
            sessions,
            fake.client,
            Actor(user_id=user_id, source="person", interface="web"),
            SecretStr(OWN),
        )

    fake.on_create = save_own_meanwhile
    with pytest.raises(ModelKeyError, match="already has a model key"):
        await model_keys.provision(sessions, fake.client, "ada@example.test")
    # The key the operator's provision created is gone from OpenRouter too.
    assert fake.created == {}
    assert (await browser.koach.get("/api/model-key")).json()["source"] == "own"


async def test_operator_commands_provision_with_a_limit_and_backfill(
    provisioning, sessions, fake, monkeypatch, capsys
):
    async def user(email: str) -> UUID:
        return await ensure_user(
            sessions,
            issuer=ISSUER,
            subject=email,
            email=email,
            time_zone="UTC",
            units="metric",
            openrouter=fake.client,
            config=settings.model_copy(
                update={"openrouter_management_key": SecretStr("")}
            ),
        )

    # Lin and Zed are not on the allowlist; the operator still provisions Lin.
    ada, grace, _, zed = [
        await user(e)
        for e in (
            "ada@example.test",
            "grace@example.test",
            "lin@example.test",
            "zed@example.test",
        )
    ]
    monkeypatch.setattr(cli, "async_session", sessions)
    monkeypatch.setattr(cli, "OpenRouterKeys", lambda: fake.client)
    monkeypatch.setattr(cli, "engine", _NoDispose())

    # A one-off $1 allowance, with no reset.
    code = await cli.run(
        argparse.Namespace(
            command="provision",
            email="lin@example.test",
            missing=False,
            limit_usd=Decimal("1"),
            reset="none",
        )
    )
    assert code == 0
    printed = capsys.readouterr().out
    assert _result(printed)["limit_reset"] is None
    assert json.loads(fake.calls("POST", "/keys")[0].content)["limit"] == 1.0
    assert not any(key in printed for key in fake.created.values())

    # Lin has a key and Zed may not sign in, so only Ada and Grace get one.
    code = await cli.run(
        argparse.Namespace(
            command="provision",
            email=None,
            missing=True,
            limit_usd=model_keys.DEFAULT_LIMIT_USD,
            reset="monthly",
        )
    )
    assert code == 0
    backfilled = set(_result(capsys.readouterr().out)["provisioned"])
    assert backfilled == {str(ada), str(grace)}
    assert str(zed) not in backfilled
    assert len(fake.created) == 3

    # A second provision for Lin is refused, and costs no OpenRouter key.
    code = await cli.run(
        argparse.Namespace(
            command="provision",
            email="lin@example.test",
            missing=False,
            limit_usd=Decimal("10"),
            reset="monthly",
        )
    )
    assert code == 1
    assert _result(capsys.readouterr().out)["error"] == "model_key_exists"
    assert len(fake.calls("POST", "/keys")) == 3


def _result(printed: str) -> dict:
    """The command's JSON line, after any log lines."""
    return json.loads(printed.strip().splitlines()[-1])


class _NoDispose:
    """The test's engine outlives one command."""

    async def dispose(self) -> None:
        pass


@pytest.mark.parametrize("limit", ["-1", "1000000", "NaN", "Infinity"])
async def test_a_limit_openrouter_would_refuse_is_refused_before_creating_a_key(
    provisioning, browsers, sessions, fake, limit
):
    await _signed_in(browsers)
    await model_keys.revoke(sessions, fake.client, "ada@example.test")
    with pytest.raises(ModelKeyError) as refused:
        await model_keys.provision(
            sessions, fake.client, "ada@example.test", Decimal(limit)
        )
    assert refused.value.code == "invalid_limit"
    assert len(fake.calls("POST", "/keys")) == 1


async def test_a_sub_cent_limit_is_stored_as_sent(
    provisioning, browsers, sessions, fake
):
    browser, _ = await _signed_in(browsers)
    await model_keys.revoke(sessions, fake.client, "ada@example.test")
    await model_keys.provision(
        sessions, fake.client, "ada@example.test", Decimal("2.505"), None
    )
    sent = json.loads(fake.calls("POST", "/keys")[-1].content)["limit"]
    shown = (await browser.koach.get("/api/model-key")).json()["limit_usd"]
    assert Decimal(str(sent)) == Decimal(shown) == Decimal("2.50")


# --- the User's own key ----------------------------------------------------------


async def test_an_own_key_is_checked_stored_encrypted_replaced_and_removed(
    browsers, fake, sessions, owner_engine, capsys
):
    browser, user_id = await _signed_in(browsers)
    saved = await browser.koach.put("/api/model-key", json={"key": f"  {OWN}\n"})
    assert saved.status_code == 200, saved.text
    assert saved.json() == {
        "source": "own",
        "hint": "ab12",
        "limit_usd": None,
        "limit_reset": None,
    }
    [check] = fake.calls("GET", "/key")
    assert check.headers["authorization"] == f"Bearer {OWN}"
    assert await _key(sessions, user_id) == OWN
    # Encrypted under the configured key: the database never holds it in clear.
    [(ciphertext,)] = await _rows(
        owner_engine, "SELECT ciphertext FROM model_key_secrets"
    )
    fernet = Fernet(settings.model_key_encryption_key.get_secret_value())
    assert fernet.decrypt(ciphertext).decode() == OWN
    assert OWN not in await _everything(owner_engine)

    # Replacing it keeps one live key and deletes the old secret.
    replaced = await browser.koach.put("/api/model-key", json={"key": OTHER})
    assert replaced.json()["hint"] == "cd34"
    assert await _key(sessions, user_id) == OTHER
    assert len(await _rows(owner_engine, "SELECT * FROM model_key_secrets")) == 1
    live = "SELECT count(*) FROM model_keys WHERE deleted_at IS NULL"
    assert (await _rows(owner_engine, live))[0][0] == 1

    removed = await browser.koach.delete("/api/model-key")
    assert removed.json()["source"] is None
    assert await model_keys.key_for(sessions, user_id) is None
    assert await _rows(owner_engine, "SELECT * FROM model_key_secrets") == []
    # Removing again changes nothing.
    assert (await browser.koach.delete("/api/model-key")).status_code == 200
    assert (await _rows(owner_engine, "SELECT count(*) FROM model_keys"))[0][0] == 2
    # Every write is audited, with the hint and never the key.
    audited = await _rows(
        owner_engine,
        "SELECT operation FROM audit_log WHERE table_name = 'model_keys' ORDER BY id",
    )
    assert [op for (op,) in audited] == ["INSERT", "UPDATE", "INSERT", "UPDATE"]
    logs = capsys.readouterr()
    for key in (OWN, OTHER):
        assert key not in logs.out + logs.err
        assert key not in saved.text + replaced.text + removed.text


@pytest.mark.parametrize(
    ("key", "code", "status", "asked"),
    [
        ("not-a-key", "model_key_invalid", 422, False),
        ("sk-or-v1-short", "model_key_invalid", 422, False),
        # A pasted smart quote or space: never sent, never a 500.
        ("sk-or-synthown01ab1’", "model_key_invalid", 422, False),
        ("sk-or-synth own01ab12", "model_key_invalid", 422, False),
        ("sk-or-synthunknown99", "model_key_rejected", 422, True),
        (MANAGEMENT, "model_key_rejected", 422, True),
    ],
)
async def test_a_key_openrouter_would_not_run_is_refused(
    browsers, fake, owner_engine, key, code, status, asked
):
    browser, _ = await _signed_in(browsers)
    refused = await browser.koach.put("/api/model-key", json={"key": key})
    assert refused.status_code == status
    assert refused.json()["error"]["code"] == code
    assert key not in refused.text
    assert bool(fake.calls("GET", "/key")) == asked
    assert await _rows(owner_engine, "SELECT * FROM model_keys") == []


async def test_openrouter_down_is_a_failure_not_a_saved_key(
    browsers, fake, owner_engine
):
    browser, _ = await _signed_in(browsers)
    fake.down = True
    refused = await browser.koach.put("/api/model-key", json={"key": OWN})
    assert refused.status_code == 502
    assert refused.json()["error"]["code"] == "model_key_unavailable"
    assert await _rows(owner_engine, "SELECT * FROM model_keys") == []


async def test_a_body_that_fails_validation_never_echoes_the_key(browsers):
    browser, _ = await _signed_in(browsers)
    refused = await browser.koach.put("/api/model-key", json={"key": [OWN]})
    assert refused.status_code == 422
    assert OWN not in refused.text


async def test_a_provisioned_key_is_changed_only_by_the_operator(
    provisioning, browsers, fake
):
    browser, _ = await _signed_in(browsers)
    for refused in (
        await browser.koach.put("/api/model-key", json={"key": OWN}),
        await browser.koach.delete("/api/model-key"),
    ):
        assert refused.status_code == 409
        assert refused.json()["error"]["code"] == "model_key_provisioned"
    assert (await browser.koach.get("/api/model-key")).json()["source"] == "provisioned"
    assert fake.calls("GET", "/key") == []


async def test_key_routes_are_for_browser_sessions_only(browsers, fake):
    browser, _ = await _signed_in(browsers)
    api_key = {"Authorization": "Bearer koach_synthetic_key"}
    for response in (
        await browser.koach.get("/api/model-key", headers=api_key),
        await browser.koach.put("/api/model-key", json={"key": OWN}, headers=api_key),
        await browser.koach.delete("/api/model-key", headers=api_key),
    ):
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "browser_session_required"
    foreign = await browser.koach.put(
        "/api/model-key",
        json={"key": OWN},
        headers={"Origin": "https://evil.example.test"},
    )
    assert foreign.status_code == 403
    assert (await browsers().koach.get("/api/model-key")).status_code == 401
    assert fake.requests == []


async def test_a_key_is_unreadable_after_the_encryption_key_changes(
    browsers, sessions, monkeypatch
):
    browser, user_id = await _signed_in(browsers)
    await browser.koach.put("/api/model-key", json={"key": OWN})
    monkeypatch.setattr(
        settings, "model_key_encryption_key", SecretStr(Fernet.generate_key().decode())
    )
    with pytest.raises(ModelKeyError) as unreadable:
        await model_keys.key_for(sessions, user_id)
    assert unreadable.value.code == "model_key_unreadable"


async def test_without_an_encryption_key_nothing_is_stored(browsers, fake, monkeypatch):
    browser, _ = await _signed_in(browsers)
    monkeypatch.setattr(settings, "model_key_encryption_key", SecretStr(""))
    refused = await browser.koach.put("/api/model-key", json={"key": OWN})
    assert refused.status_code == 503
    assert refused.json()["error"]["code"] == "model_key_unconfigured"
    assert fake.requests == []


async def test_koach_app_can_only_soft_delete_keys(browsers, app_engine):
    browser, user_id = await _signed_in(browsers)
    await browser.koach.put("/api/model-key", json={"key": OWN})
    actor = (
        "SELECT set_config('koach.user_id', :u, true),"
        " set_config('koach.source', 'person', true),"
        " set_config('koach.interface', 'web', true)"
    )
    for statement in (
        "UPDATE model_keys SET hint = 'zzzz'",
        "UPDATE model_keys SET source = 'provisioned'",
        "DELETE FROM model_keys",
        "UPDATE model_key_secrets SET ciphertext = 'x'",
        "TRUNCATE model_key_secrets",
    ):
        async with app_engine.connect() as connection:
            await connection.execute(text(actor), {"u": str(user_id)})
            with pytest.raises(DBAPIError, match="permission denied"):
                await connection.execute(text(statement))


# --- Delete all my data -------------------------------------------------------------


async def test_delete_all_my_data_revokes_the_provisioned_key_first(
    provisioning, browsers, fake, sessions, owner_engine
):
    _, ada = await _signed_in(browsers)
    _, grace = await _signed_in(browsers, "grace")
    ada_key = await model_keys.key_for(sessions, ada)
    assert ada_key is not None
    ada_hash = next(
        h for h, k in fake.created.items() if k == ada_key.get_secret_value()
    )

    # OpenRouter is down: the delete must stop, with Ada's key still live.
    fake.down = True
    with pytest.raises(ModelKeyError):
        await model_keys.revoke_provisioned(sessions, ada, fake.client)
    assert await model_keys.key_for(sessions, ada) == ada_key

    fake.down = False
    await model_keys.revoke_provisioned(sessions, ada, fake.client)
    assert ada_hash not in fake.created
    # Pressing Delete again after a later failure: nothing more to revoke.
    await model_keys.revoke_provisioned(sessions, ada, fake.client)
    assert len(fake.calls("DELETE")) == 2  # the failed attempt and the revoke

    async with unit_of_work(
        Actor(user_id=ada, source="person", interface="web"), sessions
    ) as session:
        await delete_user(session, ada)
    for table in ("model_keys", "audit_log"):
        assert (
            await _rows(
                owner_engine, f"SELECT * FROM {table} WHERE user_id = :u", u=ada
            )
            == []
        )
    # Grace keeps her key.
    assert len(await _rows(owner_engine, "SELECT * FROM model_key_secrets")) == 1
    assert await model_keys.key_for(sessions, grace) is not None


async def test_delete_all_my_data_releases_the_provisioned_key(
    provisioning, browsers, fake, sessions, monkeypatch
):
    _, ada = await _signed_in(browsers)
    monkeypatch.setattr(model_keys, "OpenRouterKeys", lambda: fake.client)
    assert fake.created

    await release_account_resources(sessions, ada)

    assert fake.created == {}


async def test_a_revoke_that_failed_after_openrouter_deleted_the_key_finishes(
    provisioning, browsers, fake, sessions
):
    _, ada = await _signed_in(browsers)
    # OpenRouter deleted it, then Koach failed before recording that.
    fake.created.clear()
    await model_keys.revoke_provisioned(sessions, ada, fake.client)
    assert fake.calls("DELETE")[-1].url.path.startswith("/api/v1/keys/")
    assert await model_keys.key_for(sessions, ada) is None


async def test_delete_all_my_data_stops_without_the_management_key(
    provisioning, browsers, fake, sessions, monkeypatch
):
    _, ada = await _signed_in(browsers)
    monkeypatch.setattr(settings, "openrouter_management_key", SecretStr(""))
    with pytest.raises(ModelKeyError) as stopped:
        await model_keys.revoke_provisioned(sessions, ada, fake.client)
    assert stopped.value.code == "management_key_unconfigured"
    assert fake.calls("DELETE") == []
    assert await model_keys.key_for(sessions, ada) is not None


async def test_delete_all_my_data_leaves_an_own_key_in_the_users_account(
    browsers, fake, sessions, owner_engine
):
    browser, ada = await _signed_in(browsers)
    await browser.koach.put("/api/model-key", json={"key": OWN})
    await model_keys.revoke_provisioned(sessions, ada, fake.client)
    assert fake.calls("DELETE") == []
    async with unit_of_work(
        Actor(user_id=ada, source="person", interface="web"), sessions
    ) as session:
        await delete_user(session, ada)
    assert await _rows(owner_engine, "SELECT * FROM model_key_secrets") == []
    assert await _rows(owner_engine, "SELECT * FROM model_keys") == []
