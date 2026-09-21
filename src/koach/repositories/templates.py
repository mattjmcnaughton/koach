"""Owner-scoped workout-template persistence."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from sqlalchemy import select

from koach.models import WorkoutTemplate

if TYPE_CHECKING:
    import uuid
    from datetime import datetime

    from sqlalchemy.ext.asyncio import AsyncSession


class TemplateRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_templates(
        self, account_id: uuid.UUID, *, include_archived: bool
    ) -> list[WorkoutTemplate]:
        statement = select(WorkoutTemplate).where(
            WorkoutTemplate.account_id == account_id
        )
        if not include_archived:
            statement = statement.where(WorkoutTemplate.archived_at.is_(None))
        return list(
            await self.session.scalars(
                statement.order_by(WorkoutTemplate.name, WorkoutTemplate.created_at)
            )
        )

    async def get(
        self, account_id: uuid.UUID, template_id: uuid.UUID
    ) -> WorkoutTemplate | None:
        return await self.session.scalar(
            select(WorkoutTemplate).where(
                WorkoutTemplate.account_id == account_id,
                WorkoutTemplate.id == template_id,
            )
        )

    async def get_for_update(
        self, account_id: uuid.UUID, template_id: uuid.UUID
    ) -> WorkoutTemplate | None:
        return await self.session.scalar(
            select(WorkoutTemplate)
            .where(
                WorkoutTemplate.account_id == account_id,
                WorkoutTemplate.id == template_id,
            )
            .with_for_update()
        )

    async def create(
        self,
        account_id: uuid.UUID,
        *,
        name: str,
        activity_type: str,
        prescription: dict[str, Any],
    ) -> WorkoutTemplate:
        template = WorkoutTemplate(
            account_id=account_id,
            name=name,
            activity_type=activity_type,
            prescription=prescription,
        )
        self.session.add(template)
        await self.session.flush()
        return template

    async def update(
        self,
        template: WorkoutTemplate,
        *,
        name: str,
        activity_type: str,
        prescription: dict[str, Any],
    ) -> WorkoutTemplate:
        template.name = name
        template.activity_type = activity_type
        template.prescription = prescription
        await self.session.flush([template])
        return template

    async def archive(
        self, template: WorkoutTemplate, archived_at: datetime
    ) -> WorkoutTemplate:
        if template.archived_at is None:
            template.archived_at = archived_at
            await self.session.flush([template])
        return template
