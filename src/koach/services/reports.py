"""Report: the person's one-line note about Koach, filed as a public GitHub issue.

Issue #34, ADR 0021. The repository is public, so the issue holds the note, the
screen's name and its route, and nothing else: no User ID, email, build,
device or anything on the page. Koach stores nothing; the issue is the record.

Only the person in the browser files one (`PERSON_ONLY`): an agent filing a
public issue could copy health data from the conversation into it.

`GitHubIssues` is the only code that calls GitHub, with the token from
`GITHUB_REPORT_TOKEN`, which never leaves the server. It follows no redirects,
waits at most 10 seconds, and maps every failure to `502 report_not_filed`.
Logs record the status and timing, never the note (constitution 8.2).
"""

import re
import time
from dataclasses import dataclass

import httpx
import structlog

from koach.config import settings
from koach.errors import AppError
from koach.services.profile import require_person_in_browser
from koach.services.unit_of_work import Actor

log = structlog.get_logger(__name__)

API = "https://api.github.com"
USER_AGENT = "koach.mattjmcnaughton.com"
TITLE_LENGTH = 80


class ReportsNotSetUpError(AppError):
    status_code = 503
    code = "reports_not_set_up"

    def __init__(self) -> None:
        super().__init__("Reports aren't set up on this server yet.")


class ReportNotFiledError(AppError):
    status_code = 502
    code = "report_not_filed"

    def __init__(self) -> None:
        super().__init__("GitHub could not be reached, so the report wasn't filed.")


@dataclass(frozen=True)
class Issue:
    number: int
    url: str


def issue_text(note: str, screen: str, route: str) -> tuple[str, str]:
    """The issue's title and body.

    The note sits in a code fence longer than any run of backticks in it, so
    GitHub renders it as typed: an @mention notifies no one and #12 links nowhere.
    """
    title = note if len(note) <= TITLE_LENGTH else f"{note[: TITLE_LENGTH - 1]}…"
    longest = max((len(run) for run in re.findall(r"`+", note)), default=0)
    fence = "`" * max(3, longest + 1)
    body = (
        f"{fence}text\n{note}\n{fence}\n\n"
        f"- Screen: {screen}\n"
        f"- Route: `{route}`\n\n"
        "Filed with Koach's Report button. It attaches only the note, the screen "
        "and the route.\n"
    )
    return f"Report: {title}", body


class GitHubIssues:
    """GitHub's create-issue API; tests pass a fake transport."""

    def __init__(self, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.transport = transport

    async def create(self, token: str, repository: str, title: str, body: str) -> Issue:
        started = time.monotonic()
        try:
            async with httpx.AsyncClient(
                transport=self.transport, timeout=10, follow_redirects=False
            ) as client:
                response = await client.post(
                    f"{API}/repos/{repository}/issues",
                    json={"title": title, "body": body},
                    headers={
                        "Accept": "application/vnd.github+json",
                        "Authorization": f"Bearer {token}",
                        "User-Agent": USER_AGENT,
                        "X-GitHub-Api-Version": "2022-11-28",
                    },
                )
        except httpx.HTTPError:
            log.warning("report_request_failed")
            raise ReportNotFiledError() from None
        log.info(
            "report_request",
            status=response.status_code,
            ms=round((time.monotonic() - started) * 1000),
        )
        if response.status_code != 201:
            raise ReportNotFiledError()
        try:
            payload = response.json()
            return Issue(number=int(payload["number"]), url=str(payload["html_url"]))
        except (ValueError, KeyError, TypeError):
            raise ReportNotFiledError() from None


github = GitHubIssues()


async def file_report(actor: Actor, *, note: str, screen: str, route: str) -> Issue:
    """File the note as a public issue. Not repeat-safe: each call files one."""
    require_person_in_browser(actor)
    token = settings.github_report_token.get_secret_value()
    if not token:
        raise ReportsNotSetUpError()
    title, body = issue_text(note, screen, route)
    return await github.create(token, settings.github_report_repository, title, body)
