"""Report (issue #34, ADR 0021): file a note about Koach as a public GitHub issue.

Browser only and on `PERSON_ONLY`: `CurrentUserDep` refuses any
`Authorization` header and the service refuses any actor but the person.
"""

from fastapi import APIRouter

from koach.dependencies import CurrentUserDep, person_actor
from koach.dtos.reports import ReportFiled, ReportIn
from koach.services import reports

router = APIRouter(prefix="/api/reports", tags=["reports"])


@router.post("", status_code=201)
async def file_report(body: ReportIn, user: CurrentUserDep) -> ReportFiled:
    """File a one-line note, with the screen's name and route, as a public issue
    in Koach's GitHub repository. Nothing else is attached, and Koach keeps no
    copy. Each call files a new issue."""
    issue = await reports.file_report(
        person_actor(user), note=body.note, screen=body.screen, route=body.route
    )
    return ReportFiled(number=issue.number, url=issue.url)
