"""Sign in, Sign-ins and the R0 profile against a real Keycloak (T04, ADR 0001).

Keycloak runs the realm in tests/keycloak/koach-realm.json (`docker compose up
keycloak`, or CI's service) at `KEYCLOAK_ISSUER`. Each `Browser` keeps its own
cookies for Koach and for Keycloak, as a Home Screen app does, fills in
Keycloak's real login form, and hands the provider's redirect to the app.
"""

import argparse
import asyncio
import html
import os
import re
from collections.abc import AsyncIterator
from http.cookies import SimpleCookie
from urllib.parse import parse_qs, urlsplit
from uuid import UUID, uuid4

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from koach import seed_user
from koach.app import create_app
from koach.config import settings
from koach.dependencies import SIGN_IN_COOKIE, get_sessions
from koach.services.auth import ensure_user
from koach.services.openrouter import OpenRouterKeys
from koach.services.unit_of_work import Actor, delete_user, unit_of_work

pytestmark = pytest.mark.anyio

ORIGIN = "http://localhost:8000"
# A new profile's calorie inputs: each absent until set (T44).
# What a new profile leaves unset: the calorie inputs and the home city.
UNSET_PROFILE_FIELDS = dict.fromkeys(
    ("birth_date", "sex", "height_cm", "activity_level", "calorie_aim", "home_place")
)
ISSUER = os.environ.get("KEYCLOAK_ISSUER", "http://localhost:8180/realms/koach")
PASSWORD = "synthetic-password"
_LOGIN_FORM = re.compile(r'<form id="kc-form-login"[^>]*action="([^"]+)"')


@pytest.fixture
def sessions(app_engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(app_engine, expire_on_commit=False)


@pytest.fixture(autouse=True)
def _sign_in_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "public_origin", ORIGIN)
    monkeypatch.setattr(settings, "oidc_issuer", ISSUER)
    # Mixed case and spaces, as an operator might type them.
    monkeypatch.setattr(
        settings, "sign_up_allowlist", " Ada@Example.test, grace@example.test"
    )
    # Never mint a real OpenRouter key from a developer's .env (ADR 0007).
    monkeypatch.setattr(settings, "openrouter_management_key", SecretStr(""))


@pytest.fixture
def app(sessions: async_sessionmaker[AsyncSession]):
    app = create_app()
    app.dependency_overrides[get_sessions] = lambda: sessions
    return app


class Browser:
    """One browser or Home Screen app: its own Koach and Keycloak cookies."""

    def __init__(self, app) -> None:
        self.koach = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url=ORIGIN,
            headers={"Origin": ORIGIN},
        )
        self.keycloak = httpx.AsyncClient(
            follow_redirects=False,
            timeout=30,
            event_hooks={"request": [self._send_cookies], "response": [self._keep]},
        )
        # Keycloak's cookies, held by hand: they are Secure on http://localhost,
        # which browsers allow and httpx's cookie jar does not.
        self.keycloak_cookies: dict[str, str] = {}

    async def _send_cookies(self, request: httpx.Request) -> None:
        cookies = "; ".join(f"{k}={v}" for k, v in self.keycloak_cookies.items())
        request.headers["Cookie"] = cookies

    async def _keep(self, response: httpx.Response) -> None:
        for header in response.headers.get_list("set-cookie"):
            for name, morsel in SimpleCookie(header).items():
                if morsel["max-age"] == "0" or not morsel.value:
                    self.keycloak_cookies.pop(name, None)
                else:
                    self.keycloak_cookies[name] = morsel.value

    async def aclose(self) -> None:
        await self.koach.aclose()
        await self.keycloak.aclose()

    async def start(self, **body) -> httpx.Response:
        body = {"time_zone": "America/New_York", "language": "en-US", **body}
        return await self.koach.post("/api/auth/start", json=body)

    async def to_callback(self, username: str | None, **body) -> tuple[str, bool]:
        """Sign in at Keycloak; the callback path, and whether a form was shown."""
        started = await self.start(**body)
        assert started.status_code == 200, started.text
        page = await self.keycloak.get(started.json()["url"])
        asked = page.status_code == 200
        if asked:
            assert username, "Keycloak asked who is signing in"
            form = _LOGIN_FORM.search(page.text)
            assert form, page.text[:500]
            action = html.unescape(form.group(1))
            page = await self.keycloak.post(
                action, data={"username": username, "password": PASSWORD}
            )
        assert page.status_code == 302, page.text[:500]
        location = page.headers["location"]
        assert location.startswith(f"{ORIGIN}/api/auth/callback?"), location
        return location.removeprefix(ORIGIN), asked

    async def sign_in(self, username: str | None, **body) -> httpx.Response:
        callback, _ = await self.to_callback(username, **body)
        return await self.koach.get(callback)

    async def me(self) -> httpx.Response:
        return await self.koach.get("/api/auth/me")


@pytest.fixture
async def browsers(app) -> AsyncIterator:
    opened: list[Browser] = []

    def open_browser() -> Browser:
        opened.append(Browser(app))
        return opened[-1]

    yield open_browser
    for browser in opened:
        await browser.aclose()


async def _scalar(engine: AsyncEngine, sql: str, **params):
    async with engine.connect() as connection:
        return await connection.scalar(text(sql), params)


async def test_first_sign_in_creates_one_user_with_the_browsers_profile(
    browsers, owner_engine
):
    ada = browsers()
    landed = await ada.sign_in("ada", time_zone="America/Denver", language="en-US")
    assert landed.status_code == 303
    assert landed.headers["location"] == "/today"
    cookie = landed.headers["set-cookie"]
    assert f"{SIGN_IN_COOKIE}=" in cookie
    assert "HttpOnly" in cookie and "SameSite=lax" in cookie
    assert "Max-Age=7776000" in cookie  # 90 days

    me = (await ada.me()).json()
    assert me["email"] == "ada@example.test"
    assert me["profile"] == {
        "time_zone": "America/Denver",
        "units": "us",
        "agent_mode": "apply_directly",
        "external_agent_mode": "apply_directly",
        **UNSET_PROFILE_FIELDS,
    }

    grace = browsers()
    await grace.sign_in("grace", time_zone="Europe/London", language="en-GB")
    assert (await grace.me()).json()["profile"] == {
        "time_zone": "Europe/London",
        "units": "metric",
        "agent_mode": "apply_directly",
        "external_agent_mode": "apply_directly",
        **UNSET_PROFILE_FIELDS,
    }

    # Signing in again finds the same User and leaves the profile alone.
    again = browsers()
    await again.sign_in("ada", time_zone="Asia/Tokyo", language="ja-JP")
    assert (await again.me()).json() == me
    assert await _scalar(owner_engine, "SELECT count(*) FROM users") == 2
    assert await _scalar(owner_engine, "SELECT count(*) FROM profiles") == 2
    # The User is identified by issuer and subject; the subject is Keycloak's.
    assert (
        await _scalar(
            owner_engine,
            "SELECT issuer FROM users WHERE email = 'ada@example.test'",
        )
        == ISSUER
    )


@pytest.mark.parametrize(
    ("username", "refused"),
    [("unverified", "unverified"), ("outsider", "not_allowed")],
)
async def test_an_unverified_or_unlisted_address_is_refused(
    browsers, owner_engine, username, refused
):
    browser = browsers()
    landed = await browser.sign_in(username)
    assert landed.status_code == 303
    assert landed.headers["location"] == f"/sign-in?refused={refused}"
    assert f"{SIGN_IN_COOKIE}=" not in landed.headers.get("set-cookie", "")
    assert (await browser.me()).status_code == 401
    assert await _scalar(owner_engine, "SELECT count(*) FROM users") == 0


async def test_an_unknown_time_zone_is_refused_at_sign_in_start(browsers):
    started = await browsers().start(time_zone="Mars/Olympus_Mons")
    assert started.status_code == 400
    assert started.json()["error"]["code"] == "time_zone"


async def test_a_callback_is_used_once_and_only_by_its_browser(browsers):
    ada = browsers()
    callback, _ = await ada.to_callback("ada")
    # Another browser cannot finish this sign-in: it lacks the binding cookie.
    stolen = await browsers().koach.get(callback)
    assert stolen.headers["location"] == "/sign-in?refused=expired"
    assert (await ada.koach.get(callback)).headers["location"] == "/today"
    assert (await ada.koach.get(callback)).headers["location"] == (
        "/sign-in?refused=expired"
    )


async def test_removing_an_address_from_the_list_ends_access(browsers, monkeypatch):
    grace = browsers()
    await grace.sign_in("grace")
    assert (await grace.me()).status_code == 200
    monkeypatch.setattr(settings, "sign_up_allowlist", "ada@example.test")
    refused = await grace.me()
    assert refused.status_code == 401
    assert refused.json()["error"]["code"] == "not_signed_in"


async def test_sign_out_ends_one_sign_in_and_the_providers_session(browsers):
    phone, laptop = browsers(), browsers()
    await phone.sign_in("ada")
    await laptop.sign_in("ada")

    signed_out = await phone.koach.post("/api/auth/sign-out")
    assert signed_out.status_code == 200
    assert (await phone.me()).status_code == 401
    assert (await laptop.me()).status_code == 200

    # The browser is sent to Keycloak's logout with the ID token as the hint,
    # and Keycloak signs out without asking and returns to the sign-in page.
    logout_url = signed_out.json()["logout_url"]
    query = parse_qs(urlsplit(logout_url).query)
    assert logout_url.startswith(f"{ISSUER}/protocol/openid-connect/logout?")
    assert query["post_logout_redirect_uri"] == [f"{ORIGIN}/sign-in"]
    assert query["id_token_hint"]
    left = await phone.keycloak.get(logout_url)
    assert left.status_code == 302
    assert left.headers["location"] == f"{ORIGIN}/sign-in"

    # Keycloak's session is over: signing in asks who is signing in again.
    _, asked = await phone.to_callback("ada")
    assert asked


async def test_sign_out_everywhere_ends_every_sign_in(browsers):
    phone, laptop, other = browsers(), browsers(), browsers()
    await phone.sign_in("ada")
    await laptop.sign_in("ada")
    await other.sign_in("grace")
    assert (await laptop.koach.post("/api/auth/sign-out-everywhere")).status_code == 200
    assert (await phone.me()).status_code == 401
    assert (await laptop.me()).status_code == 401
    assert (await other.me()).status_code == 200


async def test_switching_users_on_one_browser(browsers):
    browser = browsers()
    await browser.sign_in("ada")
    signed_out = await browser.koach.post("/api/auth/sign-out")
    await browser.keycloak.get(signed_out.json()["logout_url"])
    await browser.sign_in("grace")
    assert (await browser.me()).json()["email"] == "grace@example.test"
    # With Keycloak still signed in as Grace, switching asks for an account.
    _, asked = await browser.to_callback("ada", switch=True)
    assert asked


async def test_cross_site_writes_and_api_keys_are_refused(browsers):
    browser = browsers()
    await browser.sign_in("ada")
    foreign = await browser.koach.post(
        "/api/auth/sign-out", headers={"Origin": "https://evil.example.test"}
    )
    assert foreign.status_code == 403
    assert foreign.json()["error"]["code"] == "foreign_origin"
    missing = await browser.koach.post("/api/auth/sign-out", headers={"Origin": ""})
    assert missing.status_code == 403
    form = await browser.koach.post("/api/auth/sign-out", data={"a": "b"})
    assert form.status_code == 415
    form_start = await browser.koach.post("/api/auth/start", data={"time_zone": "UTC"})
    assert form_start.status_code == 415
    key = await browser.koach.get(
        "/api/auth/me", headers={"Authorization": "Bearer koach_synthetic_key"}
    )
    assert key.status_code == 403
    assert key.json()["error"]["code"] == "browser_session_required"
    # None of them ended the Sign-in.
    assert (await browser.me()).status_code == 200


async def test_two_first_sign_ins_at_once_create_one_user(browsers, owner_engine):
    first, second = browsers(), browsers()
    callbacks = [await first.to_callback("ada"), await second.to_callback("ada")]
    landed = await asyncio.gather(
        first.koach.get(callbacks[0][0]), second.koach.get(callbacks[1][0])
    )
    assert [r.headers["location"] for r in landed] == ["/today", "/today"]
    assert await _scalar(owner_engine, "SELECT count(*) FROM users") == 1
    assert await _scalar(owner_engine, "SELECT count(*) FROM profiles") == 1
    assert await _scalar(owner_engine, "SELECT count(*) FROM sign_ins") == 2


async def test_a_sign_in_lasts_90_days_since_its_last_use(browsers, owner_engine):
    browser = browsers()
    await browser.sign_in("ada")
    last_used = (
        "UPDATE sign_ins SET last_used_at = now() - make_interval(days => :days)"
    )
    async with owner_engine.begin() as connection:
        await connection.execute(text("ALTER TABLE sign_ins DISABLE TRIGGER USER"))
        await connection.execute(text(last_used), {"days": 89})
    assert (await browser.me()).status_code == 200
    # That visit renewed it, so another 89 days later it still works.
    assert await _scalar(
        owner_engine, "SELECT now() - last_used_at < interval '1 minute' FROM sign_ins"
    )
    async with owner_engine.begin() as connection:
        await connection.execute(text(last_used), {"days": 91})
    assert (await browser.me()).status_code == 401


async def test_reads_write_nothing_within_a_day(browsers, owner_engine):
    browser = browsers()
    await browser.sign_in("ada")
    before = await _scalar(owner_engine, "SELECT count(*) FROM audit_log")
    for _ in range(3):
        assert (await browser.me()).status_code == 200
    assert await _scalar(owner_engine, "SELECT count(*) FROM audit_log") == before


async def test_user_writes_are_audited_and_identity_is_fixed(
    browsers, owner_engine, app_engine
):
    await browsers().sign_in("ada")
    audited = await _scalar(
        owner_engine,
        "SELECT string_agg(table_name || ' ' || operation, ', ' ORDER BY id)"
        " FROM audit_log",
    )
    # The exercise library is seeded with the profile, audited row by row (T13).
    assert audited == ", ".join(
        ["users INSERT", "profiles INSERT"]
        + ["exercises INSERT"] * 35
        + ["sign_ins INSERT"]
    )
    # koach_app can change only a User's email, and only as that User.
    for column in ("issuer", "subject"):
        with pytest.raises(DBAPIError, match="permission denied"):
            async with app_engine.begin() as connection:
                await connection.execute(text(f"UPDATE users SET {column} = 'x'"))
    with pytest.raises(DBAPIError, match="without an actor"):
        async with app_engine.begin() as connection:
            await connection.execute(text("UPDATE users SET email = 'x@example.test'"))


async def test_a_missing_time_zone_is_refused_like_an_unknown_one(browsers):
    started = await browsers().koach.post("/api/auth/start", json={"language": "en-US"})
    assert started.status_code == 400
    assert started.json()["error"]["code"] == "time_zone"


async def test_a_new_sign_in_ends_the_one_it_replaces(browsers):
    browser = browsers()
    await browser.sign_in("ada")
    old = browser.koach.cookies[SIGN_IN_COOKIE]
    # Signing in again in the same browser, as after the cookie was cleared
    # elsewhere or the person tapped Sign in twice.
    assert (await browser.sign_in("ada")).headers["location"] == "/today"
    assert browser.koach.cookies[SIGN_IN_COOKIE] != old
    assert (await browser.me()).status_code == 200
    stale = browsers()
    stale.koach.cookies.set(SIGN_IN_COOKIE, old)
    assert (await stale.me()).status_code == 401


async def test_the_loser_of_a_first_sign_in_race_reads_the_winners_user(
    sessions, app_engine, owner_engine
):
    winner = uuid4()
    async with app_engine.connect() as held:
        # The winner's insert, left uncommitted so the loser must wait on it.
        await held.execute(
            text(
                "SELECT set_config('koach.user_id', :u, true),"
                " set_config('koach.source', 'person', true),"
                " set_config('koach.interface', 'web', true)"
            ),
            {"u": str(winner)},
        )
        await held.execute(
            text(
                "INSERT INTO users (id, issuer, subject, email)"
                " VALUES (:u, :issuer, 'race', 'ada@example.test')"
            ),
            {"u": winner, "issuer": ISSUER},
        )
        loser = asyncio.create_task(
            ensure_user(
                sessions,
                issuer=ISSUER,
                subject="race",
                email="ada@example.test",
                time_zone="UTC",
                units="metric",
                openrouter=OpenRouterKeys(),
                config=settings,
            )
        )
        # Poll until the loser's insert is blocked on the winner's row.
        waiting = (
            "SELECT count(*) FROM pg_stat_activity WHERE wait_event_type = 'Lock'"
            " AND datname = current_database()"
        )
        for _ in range(1000):
            if await _scalar(owner_engine, waiting) or loser.done():
                break
            await asyncio.sleep(0.01)
        assert not loser.done(), "the loser did not wait for the winner"
        await held.commit()
    assert await loser == winner
    assert await _scalar(owner_engine, "SELECT count(*) FROM users") == 1
    assert await _scalar(owner_engine, "SELECT count(*) FROM profiles") == 1


async def test_delete_all_my_data_removes_the_profile_and_sign_ins(
    browsers, sessions, owner_engine
):
    ada = browsers()
    await ada.sign_in("ada")
    await browsers().sign_in("grace")
    user_id = UUID((await ada.me()).json()["user_id"])
    actor = Actor(user_id=user_id, source="person", interface="web")
    async with unit_of_work(actor, sessions) as session:
        await delete_user(session, user_id)
    for table in ("users", "profiles", "sign_ins", "audit_log"):
        left = await _scalar(
            owner_engine,
            f"SELECT count(*) FROM {table} WHERE {_owner(table)} = :u",
            u=user_id,
        )
        assert left == 0, table
    assert (await ada.me()).status_code == 401
    # Grace's User is untouched.
    assert await _scalar(owner_engine, "SELECT count(*) FROM users") == 1


def _owner(table: str) -> str:
    return "id" if table == "users" else "user_id"


async def test_seeding_a_user_is_repeat_safe(sessions, app_engine, owner_engine):
    args = argparse.Namespace(
        email="Demo@Example.test",
        issuer=ISSUER,
        subject=None,
        time_zone="Europe/London",
        units="metric",
    )
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(seed_user, "async_session", sessions)
        patch.setattr(seed_user, "engine", app_engine)
        first = await seed_user._seed(args)
        assert await seed_user._seed(args) == first
    row = await _scalar(
        owner_engine,
        "SELECT u.subject || ' ' || p.time_zone || ' ' || p.units"
        " FROM users u JOIN profiles p ON p.user_id = u.id",
    )
    assert row == "seed:demo@example.test Europe/London metric"
    audited = await _scalar(owner_engine, "SELECT count(*) FROM audit_log")
    # The User, the profile and the 34 seeded exercises, once each (T13).
    assert audited == 37
    units = await _scalar(
        owner_engine, "SELECT string_agg(DISTINCT unit, ',') FROM exercises"
    )
    assert units == "kg"
