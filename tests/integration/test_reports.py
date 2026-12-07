"""Report (issue #34, ADR 0022): the person's one-line notes, kept as their data.

Signs in through the real Keycloak and runs as koach_app with its production
grants. All data is synthetic.
"""

from uuid import UUID, uuid4

import pytest
import structlog

from tests.integration import test_auth

_scalar = test_auth._scalar
_sign_in_settings = test_auth._sign_in_settings
app = test_auth.app
browsers = test_auth.browsers
sessions = test_auth.sessions

pytestmark = pytest.mark.anyio


def _report(note: str = "Bug", screen: str = "Today", route: str = "/today"):
    return {"id": str(uuid4()), "note": note, "screen": screen, "route": route}


async def _signed_in(browsers, username: str = "ada"):
    browser = browsers()
    await browser.sign_in(username)
    return browser, UUID((await browser.me()).json()["user_id"])


async def test_a_report_keeps_the_note_screen_and_route_for_its_filer_alone(
    browsers, owner_engine
):
    ada, ada_id = await _signed_in(browsers, "ada")
    grace, _ = await _signed_in(browsers, "grace")
    first = _report("Synthetic: the add row jumps", "Today", "/today")
    # Padding is trimmed; the stored note is what was meant.
    second = {
        **_report(screen="You › Reminders", route="/you/reminders"),
        "note": "  Synthetic: reminder times don't save ",
    }
    with structlog.testing.capture_logs() as logs:
        for body in (first, second):
            filed = await ada.koach.post("/api/reports", json=body)
            assert filed.status_code == 201, filed.text
    assert filed.json()["note"] == "Synthetic: reminder times don't save"
    assert "Synthetic" not in repr(logs)

    listed = await ada.koach.get("/api/reports")
    assert listed.status_code == 200, listed.text
    reports = listed.json()["reports"]
    assert [(r["id"], r["note"], r["screen"], r["route"]) for r in reports] == [
        (
            second["id"],
            "Synthetic: reminder times don't save",
            "You › Reminders",
            "/you/reminders",
        ),
        (first["id"], first["note"], "Today", "/today"),
    ]
    stored = await _scalar(
        owner_engine,
        "SELECT count(*) FROM reports WHERE user_id = :user_id",
        user_id=ada_id,
    )
    assert stored == 2
    # Another User sees none of them (constitution 5.1).
    assert (await grace.koach.get("/api/reports")).json() == {"reports": []}


async def test_filing_again_returns_the_original_and_other_input_is_a_conflict(
    browsers, owner_engine
):
    ada, _ = await _signed_in(browsers)
    body = _report("Synthetic: once")
    first = await ada.koach.post("/api/reports", json=body)
    again = await ada.koach.post("/api/reports", json=body)
    assert again.status_code == 201
    assert again.json() == first.json()
    changed = await ada.koach.post(
        "/api/reports", json={**body, "note": "Synthetic: twice"}
    )
    assert changed.status_code == 409
    assert await _scalar(owner_engine, "SELECT count(*) FROM reports") == 1


@pytest.mark.parametrize(
    "change",
    [
        {"note": ""},
        {"note": "   "},
        {"note": "two\nlines"},
        {"note": "x" * 281},
        # Numbers, IDs and query strings never ride along in the screen or route.
        {"screen": "Weight 82 kg"},
        {"route": "/today?from=2026-11-30"},
        {"route": "/connect/3f2a9c1e-0000"},
        {"route": "today"},
        {"email": "ada@example.test"},
        {"id": "not-an-id"},
    ],
)
async def test_anything_but_a_line_a_screen_and_a_route_is_refused(
    browsers, owner_engine, change
):
    ada, _ = await _signed_in(browsers)
    refused = await ada.koach.post("/api/reports", json={**_report(), **change})
    assert refused.status_code == 422, refused.text
    assert await _scalar(owner_engine, "SELECT count(*) FROM reports") == 0


async def test_signed_out_files_and_lists_nothing(browsers, owner_engine):
    stranger = browsers()
    assert (
        await stranger.koach.post("/api/reports", json=_report())
    ).status_code == 401
    assert (await stranger.koach.get("/api/reports")).status_code == 401
    assert await _scalar(owner_engine, "SELECT count(*) FROM reports") == 0
