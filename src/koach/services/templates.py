"""Transactional commands and queries for workout templates."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING

from koach.repositories.templates import TemplateRepository

if TYPE_CHECKING:
    import uuid

    from sqlalchemy.ext.asyncio import AsyncSession

    from koach.dtos.templates import TemplateCreate, TemplateUpdate
    from koach.models import Account, WorkoutTemplate


class TemplateNotFoundError(LookupError):
    pass


class TemplateService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.templates = TemplateRepository(session)

    async def list_templates(
        self, account: Account, *, include_archived: bool
    ) -> list[WorkoutTemplate]:
        return await self.templates.list_templates(
            account.id, include_archived=include_archived
        )

    async def get(self, account: Account, template_id: uuid.UUID) -> WorkoutTemplate:
        template = await self.templates.get(account.id, template_id)
        if template is None:
            raise TemplateNotFoundError
        return template

    async def create(self, account: Account, body: TemplateCreate) -> WorkoutTemplate:
        try:
            template = await self.templates.create(
                account.id,
                name=body.name,
                activity_type=body.activity_type.value,
                prescription=body.prescription,
            )
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise
        return template

    async def update(
        self,
        account: Account,
        template_id: uuid.UUID,
        body: TemplateUpdate,
    ) -> WorkoutTemplate:
        try:
            template = await self.get(account, template_id)
            fields = body.model_fields_set
            name = body.name if "name" in fields else template.name
            assert name is not None
            updated = await self.templates.update(
                template,
                name=name,
                activity_type=(
                    body.activity_type.value
                    if "activity_type" in fields and body.activity_type is not None
                    else template.activity_type
                ),
                prescription=(
                    body.prescription
                    if "prescription" in fields and body.prescription is not None
                    else template.prescription
                ),
            )
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise
        return updated

    async def archive(
        self, account: Account, template_id: uuid.UUID
    ) -> WorkoutTemplate:
        try:
            template = await self.templates.get_for_update(account.id, template_id)
            if template is None:
                raise TemplateNotFoundError
            archived = await self.templates.archive(template, datetime.now(UTC))
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise
        return archived
