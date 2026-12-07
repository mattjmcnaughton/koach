"""Report (issue #34, ADR 0022): file and list the person's notes about Koach.

Browser only and on `PERSON_ONLY`: `CurrentUserDep` refuses any
`Authorization` header and the service refuses any actor but the person.
"""

from fastapi import APIRouter, Response

from koach.dependencies import CurrentUserDep, Sessions, person_actor
from koach.dtos.reports import ReportIn, ReportOut, ReportsOut
from koach.models.reports import Report
from koach.services import reports

router = APIRouter(prefix="/api/reports", tags=["reports"])


def _out(report: Report) -> ReportOut:
    return ReportOut.model_validate(report, from_attributes=True)


@router.post("", status_code=201)
async def file_report(
    body: ReportIn, user: CurrentUserDep, sessions: Sessions
) -> ReportOut:
    """Keep a one-line note about Koach, with the screen's name and route.

    Nothing else is attached, and only the person who filed it lists it.
    Filing again with the same `id` returns the original; other input is 409.
    """
    return _out(
        await reports.file_report(
            sessions,
            person_actor(user),
            body.id,
            note=body.note,
            screen=body.screen,
            route=body.route,
        )
    )


@router.get("")
async def list_reports(
    user: CurrentUserDep, sessions: Sessions, response: Response
) -> ReportsOut:
    """The person's latest 200 reports, newest first."""
    response.headers["Cache-Control"] = "no-store"
    found = await reports.list_reports(sessions, person_actor(user))
    return ReportsOut(reports=[_out(r) for r in found])
