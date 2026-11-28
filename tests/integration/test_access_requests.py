"""Request access: signed-out visitors leave an email, once each."""

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker

from koach.app import create_app
from koach.config import settings
from koach.dependencies import get_sessions

pytestmark = pytest.mark.anyio

ORIGIN = "http://localhost:8000"


@pytest.fixture
async def client(app_engine: AsyncEngine, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "public_origin", ORIGIN)
    sessions = async_sessionmaker(app_engine, expire_on_commit=False)
    app = create_app()
    app.dependency_overrides[get_sessions] = lambda: sessions
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url=ORIGIN,
        headers={"Origin": ORIGIN},
    ) as client:
        yield client


async def _stored(engine: AsyncEngine) -> list[str]:
    async with engine.connect() as connection:
        rows = await connection.execute(
            text("SELECT email FROM access_requests ORDER BY created_at")
        )
        return [email for (email,) in rows]


async def _ask(client: httpx.AsyncClient, **body) -> httpx.Response:
    return await client.post("/api/access-requests", json=body)


async def test_an_email_is_kept_once_lowercased_without_signing_in(
    client, owner_engine
):
    first = await _ask(client, email="  Visitor@Example.TEST ")
    assert first.status_code == 202
    assert first.json() == {"requested": True}
    again = await _ask(client, email="visitor@example.test")
    assert (again.status_code, again.json()) == (202, first.json())
    assert await _stored(owner_engine) == ["visitor@example.test"]


async def test_an_allowlisted_address_gets_the_same_answer(client, monkeypatch):
    monkeypatch.setattr(settings, "sign_up_allowlist", "ada@example.test")
    answer = await _ask(client, email="ada@example.test")
    assert (answer.status_code, answer.json()) == (202, {"requested": True})


async def test_a_filled_trap_field_is_answered_but_not_stored(client, owner_engine):
    trapped = await _ask(client, email="bot@example.test", website="x" * 5000)
    assert (trapped.status_code, trapped.json()) == (202, {"requested": True})
    assert await _stored(owner_engine) == []


@pytest.mark.parametrize("email", ["no-at-sign", "two@@example.test", "a@b", ""])
async def test_not_an_address_is_refused_without_echoing_it(
    client, owner_engine, email
):
    refused = await _ask(client, email=email)
    assert refused.status_code == 422
    if email:
        assert email not in refused.text
    assert await _stored(owner_engine) == []


async def test_unknown_fields_are_refused(client):
    assert (await _ask(client, email="x@example.test", name="X")).status_code == 422


async def test_past_the_hourly_cap_a_new_email_is_refused(
    client, owner_engine, monkeypatch
):
    monkeypatch.setattr(settings, "access_requests_per_hour", 2)
    for n in (1, 2):
        assert (await _ask(client, email=f"v{n}@example.test")).status_code == 202
    capped = await _ask(client, email="v3@example.test")
    assert capped.status_code == 429
    assert capped.json()["error"]["code"] == "too_many_requests"
    # A repeat would store nothing, so it is still answered as usual.
    repeat = await _ask(client, email="v1@example.test")
    assert (repeat.status_code, repeat.json()) == (202, {"requested": True})
    # Requests older than an hour no longer count.
    async with owner_engine.begin() as connection:
        await connection.execute(
            text("UPDATE access_requests SET created_at = now() - interval '61 min'")
        )
    assert (await _ask(client, email="v3@example.test")).status_code == 202
    assert len(await _stored(owner_engine)) == 3


async def test_cross_site_and_form_posts_are_refused(client, owner_engine):
    foreign = await client.post(
        "/api/access-requests",
        json={"email": "x@example.test"},
        headers={"Origin": "https://evil.example.test"},
    )
    assert foreign.status_code == 403
    form = await client.post("/api/access-requests", data={"email": "x@example.test"})
    assert form.status_code == 415
    assert await _stored(owner_engine) == []


async def test_koach_app_can_only_add_requests(client, app_engine):
    await _ask(client, email="visitor@example.test")
    for statement in (
        "UPDATE access_requests SET email = 'x@example.test'",
        "DELETE FROM access_requests",
        "TRUNCATE access_requests",
    ):
        with pytest.raises(DBAPIError, match="permission denied"):
            async with app_engine.begin() as connection:
                await connection.execute(text(statement))
