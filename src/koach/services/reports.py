"""Report: the person's one-line note about Koach, kept as their own data.

Issue #34, ADR 0022. A Report holds the note, the screen's name and its route,
and belongs to the User who filed it (constitution 5.1): only they list it,
in You › Reports. Nothing leaves Koach, and logs never hold the note (8.2).

Filing takes a client-chosen ID, so repeating it returns the original and
different input is a conflict (3.4). Both operations are the person's in the
browser (`PERSON_ONLY`), as accanto and aleph keep their bug reports.
"""

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from koach.models.reports import Report
from koach.repositories.reports import ReportRepository
from koach.services.profile import require_person_in_browser
from koach.services.unit_of_work import Actor, unit_of_work

LISTED = 200


async def file_report(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    report_id: UUID,
    *,
    note: str,
    screen: str,
    route: str,
) -> Report:
    require_person_in_browser(actor)
    async with unit_of_work(actor, sessions) as session:
        return await ReportRepository(session, actor.user_id).create(
            report_id, note=note, screen=screen, route=route
        )


async def list_reports(
    sessions: async_sessionmaker[AsyncSession], actor: Actor
) -> Sequence[Report]:
    """The User's latest 200 reports, newest first."""
    require_person_in_browser(actor)
    async with sessions() as session:
        return await ReportRepository(session, actor.user_id).newest(LISTED)
