"""Authenticated owner routes for reusable workout templates."""

import uuid  # noqa: TC003
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession  # noqa: TC002

from koach.db import get_session
from koach.dependencies import CurrentAccount
from koach.dtos.templates import TemplateCreate, TemplateDTO, TemplateUpdate
from koach.services.templates import TemplateNotFoundError, TemplateService

router = APIRouter(prefix="/api/v1/templates", tags=["templates"])


def not_found() -> HTTPException:
    return HTTPException(status_code=404, detail="template not found")


@router.get("", response_model=list[TemplateDTO])
async def list_templates(
    account: CurrentAccount,
    session: Annotated[AsyncSession, Depends(get_session)],
    include_archived: Annotated[bool, Query()] = False,
) -> list[TemplateDTO]:
    templates = await TemplateService(session).list_templates(
        account, include_archived=include_archived
    )
    return [TemplateDTO.model_validate(template) for template in templates]


@router.post("", response_model=TemplateDTO, status_code=status.HTTP_201_CREATED)
async def create_template(
    body: TemplateCreate,
    account: CurrentAccount,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> TemplateDTO:
    return TemplateDTO.model_validate(
        await TemplateService(session).create(account, body)
    )


@router.get("/{template_id}", response_model=TemplateDTO)
async def get_template(
    template_id: uuid.UUID,
    account: CurrentAccount,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> TemplateDTO:
    try:
        return TemplateDTO.model_validate(
            await TemplateService(session).get(account, template_id)
        )
    except TemplateNotFoundError as error:
        raise not_found() from error


@router.patch("/{template_id}", response_model=TemplateDTO)
async def update_template(
    template_id: uuid.UUID,
    body: TemplateUpdate,
    account: CurrentAccount,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> TemplateDTO:
    try:
        return TemplateDTO.model_validate(
            await TemplateService(session).update(account, template_id, body)
        )
    except TemplateNotFoundError as error:
        raise not_found() from error


@router.post("/{template_id}/archive", response_model=TemplateDTO)
async def archive_template(
    template_id: uuid.UUID,
    account: CurrentAccount,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> TemplateDTO:
    try:
        return TemplateDTO.model_validate(
            await TemplateService(session).archive(account, template_id)
        )
    except TemplateNotFoundError as error:
        raise not_found() from error
