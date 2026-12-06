"""Report (issue #34, ADR 0021): a note filed as a public GitHub issue.

A fake GitHub on an `httpx.MockTransport` records every request, so tests read
exactly what left Koach: the note, the screen and the route, and nothing about
the User. Signs in through the real Keycloak. All data is synthetic.
"""

import json
from uuid import UUID

import httpx
import pytest
import structlog
from pydantic import SecretStr

from koach.config import settings
from koach.services import reports
from tests.integration import test_auth

_sign_in_settings = test_auth._sign_in_settings
app = test_auth.app
browsers = test_auth.browsers
sessions = test_auth.sessions

pytestmark = pytest.mark.anyio

TOKEN = "synthetic-github-token"
ISSUE_URL = "https://github.com/mattjmcnaughton/koach/issues/77"


class FakeGitHub:
    def __init__(self, status: int = 201) -> None:
        self.status = status
        self.requests: list[httpx.Request] = []

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.status != 201:
            return httpx.Response(self.status, json={"message": "Bad credentials"})
        return httpx.Response(201, json={"number": 77, "html_url": ISSUE_URL})


@pytest.fixture
def github(monkeypatch) -> FakeGitHub:
    fake = FakeGitHub()
    monkeypatch.setattr(
        reports, "github", reports.GitHubIssues(httpx.MockTransport(fake.handle))
    )
    monkeypatch.setattr(settings, "github_report_token", SecretStr(TOKEN))
    return fake


async def _signed_in(browsers):
    browser = browsers()
    await browser.sign_in("ada")
    me = (await browser.me()).json()
    return browser, UUID(me["user_id"]), me["email"]


async def test_a_report_files_only_the_note_screen_and_route(browsers, github):
    ada, user_id, email = await _signed_in(browsers)
    # A mention, an issue link and a run of three backticks: the body's fence
    # must be four long, so none of them renders.
    note = "Save on @octocat's #12 sheet shows ``` twice"
    with structlog.testing.capture_logs() as logs:
        filed = await ada.koach.post(
            "/api/reports",
            json={
                "note": f"  {note} ",
                "screen": "You › Reminders",
                "route": "/you/reminders",
            },
        )
    assert filed.status_code == 201, filed.text
    assert filed.json() == {"number": 77, "url": ISSUE_URL}

    [sent] = github.requests
    assert sent.method == "POST"
    assert str(sent.url) == "https://api.github.com/repos/mattjmcnaughton/koach/issues"
    assert sent.headers["authorization"] == f"Bearer {TOKEN}"
    assert json.loads(sent.content) == {
        "title": f"Report: {note}",
        "body": (
            f"````text\n{note}\n````\n\n"
            "- Screen: You › Reminders\n"
            "- Route: `/you/reminders`\n\n"
            "Filed with Koach's Report button. It attaches only the note, the "
            "screen and the route.\n"
        ),
    }
    # Nothing about who filed it reaches GitHub, and the note reaches no log.
    for secret in (str(user_id), email, "ada"):
        assert secret not in sent.content.decode()
    assert "octocat" not in repr(logs)
    assert TOKEN not in repr(logs)


async def test_a_long_note_is_cut_in_the_title_only(browsers, github):
    ada, _, _ = await _signed_in(browsers)
    note = "x" * 79 + "yz"
    filed = await ada.koach.post(
        "/api/reports", json={"note": note, "screen": "Today", "route": "/today"}
    )
    assert filed.status_code == 201, filed.text
    sent = json.loads(github.requests[0].content)
    assert sent["title"] == "Report: " + "x" * 79 + "…"
    assert f"\n{note}\n" in sent["body"]


@pytest.mark.parametrize(
    "body",
    [
        {"note": "", "screen": "Today", "route": "/today"},
        {"note": "   ", "screen": "Today", "route": "/today"},
        {"note": "two\nlines", "screen": "Today", "route": "/today"},
        {"note": "x" * 281, "screen": "Today", "route": "/today"},
        # Numbers, IDs and query strings never ride along in the screen or route.
        {"note": "Bug", "screen": "Weight 82 kg", "route": "/today"},
        {"note": "Bug", "screen": "Today", "route": "/today?from=2026-11-30"},
        {"note": "Bug", "screen": "Today", "route": "/connect/3f2a9c1e-0000"},
        {"note": "Bug", "screen": "Today", "route": "today"},
        {
            "note": "Bug",
            "screen": "Today",
            "route": "/today",
            "email": "ada@example.test",
        },
        {"note": "Bug", "screen": "Today"},
    ],
)
async def test_anything_but_a_line_a_screen_and_a_route_is_refused(
    browsers, github, body
):
    ada, _, _ = await _signed_in(browsers)
    refused = await ada.koach.post("/api/reports", json=body)
    assert refused.status_code == 422, refused.text
    assert github.requests == []


async def test_without_a_token_nothing_is_sent(browsers, github, monkeypatch):
    monkeypatch.setattr(settings, "github_report_token", SecretStr(""))
    ada, _, _ = await _signed_in(browsers)
    refused = await ada.koach.post(
        "/api/reports", json={"note": "Bug", "screen": "Today", "route": "/today"}
    )
    assert refused.status_code == 503
    assert refused.json()["error"]["code"] == "reports_not_set_up"
    assert github.requests == []


@pytest.mark.parametrize("status", [401, 422, 500])
async def test_a_refusal_from_github_is_a_failure_not_a_report(
    browsers, github, status
):
    github.status = status
    ada, _, _ = await _signed_in(browsers)
    failed = await ada.koach.post(
        "/api/reports", json={"note": "Bug", "screen": "Today", "route": "/today"}
    )
    assert failed.status_code == 502
    assert failed.json()["error"]["code"] == "report_not_filed"
    assert TOKEN not in failed.text


async def test_signed_out_files_nothing(browsers, github):
    stranger = browsers()
    refused = await stranger.koach.post(
        "/api/reports", json={"note": "Bug", "screen": "Today", "route": "/today"}
    )
    assert refused.status_code == 401
    assert github.requests == []
