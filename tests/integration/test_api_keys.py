"""API keys (T21, ACC-2, PLAT-6, TDD 8a): shown once, stored as a SHA-256 hash,
managed only from a signed-in browser.

Credential routes, the model key's and the API keys', refuse any
`Authorization` header, a working API key included.
"""

import asyncio
import hashlib
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from tests.integration import test_auth

_scalar = test_auth._scalar
_sign_in_settings = test_auth._sign_in_settings
app = test_auth.app
browsers = test_auth.browsers
sessions = test_auth.sessions

pytestmark = pytest.mark.anyio


async def _signed_in(browsers, name: str = "ada"):
    browser = browsers()
    await browser.sign_in(name)
    return browser, UUID((await browser.me()).json()["user_id"])


async def _create(browser, name: str = "Claude Code", key_id=None):
    response = await browser.koach.post(
        "/api/api-keys", json={"id": str(key_id or uuid4()), "name": name}
    )
    assert response.status_code == 200, response.text
    return response.json()


async def test_a_key_is_shown_once_and_stored_only_as_its_sha256(
    browsers, owner_engine
):
    ada, user_id = await _signed_in(browsers)
    key_id = uuid4()
    created = await _create(ada, "  Claude Code ", key_id)
    key = created["key"]
    assert created["name"] == "Claude Code"
    assert created["revoked_at"] is None and created["last_used_at"] is None
    assert len(key) >= 43

    stored = await _scalar(
        owner_engine, "SELECT key_hash FROM api_keys WHERE id = :i", i=key_id
    )
    assert stored == hashlib.sha256(key.encode()).hexdigest()
    # The key itself is in no table, the audit log included.
    async with owner_engine.connect() as connection:
        dump = await connection.scalar(
            text(
                "SELECT string_agg(to_jsonb(a)::text, '') FROM audit_log a"
                " WHERE user_id = :u"
            ),
            {"u": user_id},
        )
    assert key not in dump
    assert "api_keys" in dump

    listed = (await ada.koach.get("/api/api-keys")).json()["keys"]
    assert [k["id"] for k in listed] == [str(key_id)]
    assert "key" not in listed[0]
    assert key not in str(listed)

    # A repeated create returns the row without the key; another name conflicts.
    again = await _create(ada, "Claude Code", key_id)
    assert again["key"] is None and again["id"] == str(key_id)
    other = await ada.koach.post(
        "/api/api-keys", json={"id": str(key_id), "name": "Codex"}
    )
    assert other.status_code == 409


async def test_revoking_stamps_revoked_at_once_and_is_per_user(browsers):
    ada, _ = await _signed_in(browsers)
    grace, _ = await _signed_in(browsers, "grace")
    created = await _create(ada)
    revoked = await ada.koach.delete(f"/api/api-keys/{created['id']}")
    assert revoked.status_code == 200
    stamped = revoked.json()["revoked_at"]
    assert stamped is not None
    again = await ada.koach.delete(f"/api/api-keys/{created['id']}")
    assert again.json()["revoked_at"] == stamped
    # Another User's key is not found, and stays live.
    theirs = await _create(grace, "Codex")
    assert (await ada.koach.delete(f"/api/api-keys/{theirs['id']}")).status_code == 404
    assert (await grace.koach.get("/api/api-keys")).json()["keys"][0][
        "revoked_at"
    ] is None
    assert (await grace.koach.get("/api/api-keys")).json()["keys"][0]["id"] == theirs[
        "id"
    ]
    assert len((await ada.koach.get("/api/api-keys")).json()["keys"]) == 1


async def test_credential_routes_refuse_api_keys_and_any_authorization(browsers):
    ada, _ = await _signed_in(browsers)
    key = (await _create(ada))["key"]
    for authorization in (f"Bearer {key}", "Bearer synthetic-not-a-key"):
        headers = {"Authorization": authorization}
        for method, path, body in (
            ("GET", "/api/api-keys", None),
            ("POST", "/api/api-keys", {"id": str(uuid4()), "name": "Sneaky"}),
            ("DELETE", f"/api/api-keys/{uuid4()}", None),
            ("GET", "/api/model-key", None),
            ("PUT", "/api/model-key", {"key": "sk-or-synthetic-0000000000"}),
            ("DELETE", "/api/model-key", None),
            ("PUT", "/api/agent-mode", {"agent_mode": "apply_directly"}),
            ("POST", "/api/delete-all-my-data", None),
        ):
            response = await ada.koach.request(method, path, headers=headers, json=body)
            assert response.status_code == 403, (method, path)
            assert response.json()["error"]["code"] == "browser_session_required"
    assert len((await ada.koach.get("/api/api-keys")).json()["keys"]) == 1
    assert (await browsers().koach.get("/api/api-keys")).status_code == 401
    foreign = await ada.koach.post(
        "/api/api-keys",
        json={"id": str(uuid4()), "name": "Cross-site"},
        headers={"Origin": "https://evil.example.test"},
    )
    assert foreign.status_code == 403


async def test_koach_app_may_only_stamp_use_and_revocation(browsers, app_engine):
    ada, _ = await _signed_in(browsers)
    key_id = (await _create(ada))["id"]
    for sql in (
        "UPDATE api_keys SET name = 'Renamed' WHERE id = :i",
        "UPDATE api_keys SET key_hash = repeat('0', 64) WHERE id = :i",
        "DELETE FROM api_keys WHERE id = :i",
    ):
        async with app_engine.connect() as connection:
            with pytest.raises(DBAPIError, match="permission denied"):
                await connection.execute(text(sql), {"i": key_id})


async def test_the_same_create_at_once_answers_as_a_repeat(browsers):
    ada, _ = await _signed_in(browsers)
    key_id = str(uuid4())
    body = {"id": key_id, "name": "Claude Code"}
    first, second = await asyncio.gather(
        ada.koach.post("/api/api-keys", json=body),
        ada.koach.post("/api/api-keys", json=body),
    )
    assert {first.status_code, second.status_code} == {200}
    # Exactly one of them carries the key; the other is the repeat.
    assert sorted(r.json()["key"] is None for r in (first, second)) == [False, True]
    assert len((await ada.koach.get("/api/api-keys")).json()["keys"]) == 1


async def test_use_is_stamped_at_most_once_an_hour(browsers, sessions, owner_engine):
    from koach.services.api_keys import authenticate_key

    ada, _ = await _signed_in(browsers)
    created = await _create(ada)
    stamped = "SELECT last_used_at FROM api_keys WHERE id = :i"
    audited = (
        "SELECT count(*) FROM audit_log WHERE table_name = 'api_keys'"
        " AND after->>'id' = :i AND operation = 'UPDATE'"
    )
    assert await authenticate_key(sessions, created["key"]) is not None
    first = await _scalar(owner_engine, stamped, i=created["id"])
    assert first is not None
    assert await authenticate_key(sessions, created["key"]) is not None
    assert await _scalar(owner_engine, stamped, i=created["id"]) == first
    assert await _scalar(owner_engine, audited, i=created["id"]) == 1
    # An hour later it is stamped again.
    async with owner_engine.begin() as connection:
        await connection.execute(
            text("ALTER TABLE api_keys DISABLE TRIGGER api_keys_audit")
        )
        await connection.execute(
            text(
                "UPDATE api_keys SET last_used_at = now() - interval '61 minutes'"
                " WHERE id = :i"
            ),
            {"i": created["id"]},
        )
        await connection.execute(
            text("ALTER TABLE api_keys ENABLE TRIGGER api_keys_audit")
        )
    assert await authenticate_key(sessions, created["key"]) is not None
    assert await _scalar(owner_engine, stamped, i=created["id"]) > first
