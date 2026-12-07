"""Data access for Reports, scoped to one User."""

from collections.abc import Sequence

from koach.models.reports import Report
from koach.repositories.base import UserRepository


class ReportRepository(UserRepository[Report]):
    model = Report

    async def newest(self, limit: int) -> Sequence[Report]:
        return (
            await self.session.scalars(
                self.select()
                .order_by(Report.created_at.desc(), Report.id.desc())
                .limit(limit)
            )
        ).all()
