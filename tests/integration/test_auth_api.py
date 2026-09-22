from __future__ import annotations

import asyncio
import base64
import html
import json
import re
import uuid
from typing import TYPE_CHECKING

import httpx
import pytest
from httpx import ASGITransport, AsyncClient
from itsdangerous import TimestampSigner
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from koach import db
from koach.app import create_app
from koach.auth import AuthIdentity
from koach.config import settings
from koach.models import Account
from koach.repositories.accounts import AccountRepository
from koach.services.auth import AuthService

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Generator

    from fastapi import FastAPI

APP_BASE_URL = "http://127.0.0.1:8000"
LOGIN_FORM_ACTION = re.compile(
    r'<form[^>]*id="kc-form-login"[^>]*action="([^"]+)"', re.IGNORECASE
)


class StubOAuthClient:
    async def authorize_access_token(self, _request):
        return {"userinfo": {"iss": "stub", "sub": "stub"}}


@pytest.fixture
def auth_app(
    isolated_database: str, monkeypatch: pytest.MonkeyPatch
) -> Generator[FastAPI]:
    engine = create_async_engine(isolated_database, poolclass=NullPool)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(db, "async_session", session_factory)
    yield create_app()
    asyncio.run(engine.dispose())


@pytest.fixture
async def client(auth_app: FastAPI) -> AsyncGenerator[AsyncClient]:
    async with AsyncClient(
        transport=ASGITransport(app=auth_app),
        base_url=APP_BASE_URL,
        headers={"Origin": APP_BASE_URL},
    ) as value:
        yield value


@pytest.fixture
async def keycloak_client() -> AsyncGenerator[AsyncClient]:
    async with AsyncClient(follow_redirects=False) as value:
        yield value


def owner_identity() -> AuthIdentity:
    return AuthIdentity(settings.owner_oidc_issuer, settings.owner_oidc_subject)


def decoded_session(client: AsyncClient) -> dict[str, str]:
    signed = client.cookies["session"].encode()
    encoded = TimestampSigner(settings.session_secret_key).unsign(signed)
    return json.loads(base64.b64decode(encoded))


async def sign_in(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
    identity: AuthIdentity,
) -> None:
    monkeypatch.setattr(
        "koach.routers.auth.oauth.create_client", lambda _provider: StubOAuthClient()
    )
    monkeypatch.setattr("koach.routers.auth.fetch_identity", lambda _token: identity)
    response = await client.get("/auth/callback", follow_redirects=False)
    assert response.status_code == 303


def cookie_header(client: AsyncClient) -> str:
    return "; ".join(f"{name}={value}" for name, value in client.cookies.items())


async def run_real_code_flow(
    client: AsyncClient,
    keycloak_client: AsyncClient,
    *,
    username: str,
    password: str,
) -> httpx.Response:
    login = await client.get("/auth/login", follow_redirects=False)
    assert login.status_code == 302
    authorize_url = login.headers["location"]
    assert authorize_url.startswith(settings.oidc_issuer)

    form_page = await keycloak_client.get(authorize_url, follow_redirects=True)
    assert form_page.status_code == 200
    match = LOGIN_FORM_ACTION.search(form_page.text)
    assert match is not None

    submitted = await keycloak_client.post(
        html.unescape(match.group(1)),
        data={"username": username, "password": password},
        headers={"cookie": cookie_header(keycloak_client)},
    )
    assert submitted.status_code in (302, 303)
    callback_url = submitted.headers["location"]
    assert callback_url.startswith(f"{APP_BASE_URL}/auth/callback")
    return await client.get(callback_url, follow_redirects=False)


@pytest.mark.anyio
async def test_session_is_public_but_account_requires_auth(client: AsyncClient) -> None:
    response = await client.get("/api/v1/auth/session")
    assert response.status_code == 200
    assert response.json() == {"authenticated": False, "account": None}
    assert (await client.get("/api/v1/account")).status_code == 401
    assert (await client.get("/healthz")).status_code == 200


@pytest.mark.anyio
async def test_owner_login_reuses_account_and_persists_time_zone(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    await sign_in(client, monkeypatch, owner_identity())
    await sign_in(client, monkeypatch, owner_identity())

    cookie_payload = decoded_session(client)
    assert set(cookie_payload) == {"account_id"}
    uuid.UUID(cookie_payload["account_id"])

    session_response = await client.get("/api/v1/auth/session")
    assert session_response.status_code == 200
    assert session_response.json()["authenticated"] is True

    updated = await client.patch(
        "/api/v1/account", json={"time_zone": "America/New_York"}
    )
    assert updated.status_code == 200
    assert updated.json()["time_zone"] == "America/New_York"
    assert (await client.get("/api/v1/account")).json() == updated.json()

    async with db.async_session() as database_session:
        count = await database_session.scalar(select(func.count(Account.id)))
    assert count == 1


@pytest.mark.anyio
async def test_invalid_time_zone_preserves_saved_value(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    await sign_in(client, monkeypatch, owner_identity())
    response = await client.patch(
        "/api/v1/account", json={"time_zone": "Not/A_Real_Zone"}
    )
    assert response.status_code == 422
    assert (await client.get("/api/v1/account")).json()["time_zone"] == "UTC"


@pytest.mark.anyio
async def test_unallowed_identity_creates_no_account_or_session(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    await sign_in(
        client,
        monkeypatch,
        AuthIdentity(settings.owner_oidc_issuer, "not-the-owner"),
    )
    assert client.cookies.get("session") is None
    assert (await client.get("/api/v1/auth/session")).json()["authenticated"] is False
    async with db.async_session() as database_session:
        count = await database_session.scalar(select(func.count(Account.id)))
    assert count == 0


@pytest.mark.anyio
async def test_request_identity_inputs_cannot_select_another_account(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    await sign_in(client, monkeypatch, owner_identity())
    other_id = uuid.uuid4()
    async with db.async_session() as database_session:
        database_session.add(
            Account(
                id=other_id,
                auth_issuer="https://other.example",
                auth_subject="other",
                time_zone="Europe/London",
            )
        )
        await database_session.commit()

    response = await client.get(
        f"/api/v1/account?account_id={other_id}",
        headers={"X-Account-ID": str(other_id), "X-OIDC-Subject": "other"},
    )
    assert response.status_code == 200
    assert response.json()["id"] != str(other_id)
    assert response.json()["time_zone"] == "UTC"
    assert (
        await client.patch(
            "/api/v1/account",
            json={"account_id": str(other_id), "time_zone": "Europe/London"},
        )
    ).status_code == 422


@pytest.mark.anyio
async def test_malformed_stale_and_unallowed_sessions_fail_closed(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    client.cookies.set("session", "not-a-signed-cookie")
    assert (await client.get("/api/v1/auth/session")).json()["authenticated"] is False

    await sign_in(client, monkeypatch, owner_identity())
    async with db.async_session() as database_session:
        account = await database_session.scalar(select(Account))
        assert account is not None
        account.auth_subject = "no-longer-allowed"
        await database_session.commit()
    assert (await client.get("/api/v1/auth/session")).json()["authenticated"] is False
    assert (await client.get("/api/v1/account")).status_code == 401


@pytest.mark.anyio
async def test_logout_clears_local_session(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    await sign_in(client, monkeypatch, owner_identity())
    assert (await client.post("/auth/logout")).status_code == 204
    assert (await client.get("/api/v1/account")).status_code == 401


@pytest.mark.anyio
async def test_cookie_authenticated_mutations_require_exact_same_origin(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    await sign_in(client, monkeypatch, owner_identity())

    client.headers.pop("Origin")
    missing = await client.patch(
        "/api/v1/account", json={"time_zone": "America/New_York"}
    )
    null = await client.patch(
        "/api/v1/account",
        headers={"Origin": "null"},
        json={"time_zone": "America/New_York"},
    )
    rejected_origins = (
        "https://attacker.example",
        "null",
        f"{APP_BASE_URL} https://attacker.example",
        f"{APP_BASE_URL}, https://attacker.example",
        "http://127.0.0.1:80",
        f"{APP_BASE_URL}/path",
        f"{APP_BASE_URL}?",
        f"{APP_BASE_URL}#",
    )
    rejected = [
        await client.patch(
            "/api/v1/account",
            headers={"Origin": origin},
            json={"time_zone": "America/New_York"},
        )
        for origin in rejected_origins
    ]

    assert missing.status_code == null.status_code == 403
    assert {response.status_code for response in rejected} == {403}
    assert (await client.get("/api/v1/account")).json()["time_zone"] == "UTC"

    accepted = await client.patch(
        "/api/v1/account",
        headers={"Origin": APP_BASE_URL},
        json={"time_zone": "America/New_York"},
    )
    assert accepted.status_code == 200


@pytest.mark.anyio
async def test_csrf_guard_preserves_safe_reads_and_anonymous_api_401(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    client.headers.pop("Origin")
    anonymous = await client.patch(
        "/api/v1/account", json={"time_zone": "America/New_York"}
    )
    assert anonymous.status_code == 401

    await sign_in(client, monkeypatch, owner_identity())
    assert (await client.get("/api/v1/account")).status_code == 200


@pytest.mark.anyio
async def test_authenticated_logout_requires_same_origin(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    client.headers.pop("Origin")
    assert (await client.post("/auth/logout")).status_code == 204

    await sign_in(client, monkeypatch, owner_identity())

    assert (await client.post("/auth/logout")).status_code == 403
    assert (await client.get("/api/v1/account")).status_code == 200
    assert (
        await client.post(
            "/auth/logout", headers={"Origin": "https://attacker.example"}
        )
    ).status_code == 403
    assert (await client.get("/api/v1/account")).status_code == 200

    assert (
        await client.post("/auth/logout", headers={"Origin": APP_BASE_URL})
    ).status_code == 204
    assert (await client.get("/api/v1/account")).status_code == 401


@pytest.mark.anyio
async def test_concurrent_first_logins_converge(
    auth_app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    barrier = asyncio.Barrier(2)
    original_create = AccountRepository.create

    async def barriered_create(self, identity, *, time_zone):
        await barrier.wait()
        return await original_create(self, identity, time_zone=time_zone)

    monkeypatch.setattr(AccountRepository, "create", barriered_create)

    async def login_once() -> uuid.UUID:
        async with db.async_session() as database_session:
            return (await AuthService(database_session).sign_in(owner_identity())).id

    first, second = await asyncio.gather(login_once(), login_once())
    assert first == second
    async with db.async_session() as database_session:
        count = await database_session.scalar(select(func.count(Account.id)))
    assert count == 1


@pytest.mark.anyio
@pytest.mark.external
async def test_real_keycloak_owner_code_flow_provisions_session(
    client: AsyncClient, keycloak_client: AsyncClient
) -> None:
    callback = await run_real_code_flow(
        client,
        keycloak_client,
        username="owner",
        password="owner-dev",
    )
    assert callback.status_code == 303
    assert callback.headers["location"] == "/"
    assert set(decoded_session(client)) == {"account_id"}

    account_response = await client.get("/api/v1/account")
    assert account_response.status_code == 200
    async with db.async_session() as database_session:
        account = await database_session.scalar(select(Account))
    assert account is not None
    assert account.auth_issuer == settings.owner_oidc_issuer
    assert account.auth_subject == settings.owner_oidc_subject


@pytest.mark.anyio
@pytest.mark.external
async def test_real_keycloak_denied_identity_gets_no_account_or_session(
    client: AsyncClient, keycloak_client: AsyncClient
) -> None:
    callback = await run_real_code_flow(
        client,
        keycloak_client,
        username="denied",
        password="denied-dev",
    )
    assert callback.status_code == 303
    assert callback.headers["location"] == "/login?error=access_denied"
    assert client.cookies.get("session") is None
    async with db.async_session() as database_session:
        count = await database_session.scalar(select(func.count(Account.id)))
    assert count == 0
