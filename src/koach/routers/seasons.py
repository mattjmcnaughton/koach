"""Authenticated owner routes for health seasons and goals."""

import uuid  # noqa: TC003
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession  # noqa: TC002

from koach.db import get_session
from koach.dependencies import CurrentAccount
from koach.dtos.seasons import (
    GoalCreate,
    GoalDTO,
    GoalUpdate,
    SeasonCreate,
    SeasonDetail,
    SeasonDTO,
    SeasonUpdate,
)
from koach.models import HealthSeason
from koach.services.seasons import (
    GoalNotFoundError,
    SeasonNotFoundError,
    SeasonService,
)

router = APIRouter(prefix="/api/v1/seasons", tags=["seasons"])


def not_found() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND, detail="season not found"
    )


async def detail(
    service: SeasonService, account: CurrentAccount, season: HealthSeason
) -> SeasonDetail:
    goals = await service.list_goals(account, season.id)
    return SeasonDetail(
        **SeasonDTO.model_validate(season).model_dump(),
        goals=[GoalDTO.model_validate(goal) for goal in goals],
    )


@router.get("", response_model=list[SeasonDTO])
async def list_seasons(
    account: CurrentAccount,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> list[SeasonDTO]:
    seasons = await SeasonService(session).list_seasons(account)
    return [SeasonDTO.model_validate(season) for season in seasons]


@router.post("", response_model=SeasonDTO, status_code=status.HTTP_201_CREATED)
async def create_season(
    body: SeasonCreate,
    account: CurrentAccount,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> SeasonDTO:
    season = await SeasonService(session).create(account, body)
    return SeasonDTO.model_validate(season)


@router.get("/current", response_model=SeasonDetail | None)
async def get_current_season(
    account: CurrentAccount,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> SeasonDetail | None:
    service = SeasonService(session)
    season = await service.get_current(account)
    if season is None:
        return None
    return await detail(service, account, season)


@router.get("/{season_id}", response_model=SeasonDetail)
async def get_season(
    season_id: uuid.UUID,
    account: CurrentAccount,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> SeasonDetail:
    try:
        service = SeasonService(session)
        season = await service.get(account, season_id)
        return await detail(service, account, season)
    except SeasonNotFoundError as error:
        raise not_found() from error


@router.patch("/{season_id}", response_model=SeasonDTO)
async def update_season(
    season_id: uuid.UUID,
    body: SeasonUpdate,
    account: CurrentAccount,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> SeasonDTO:
    try:
        season = await SeasonService(session).update(account, season_id, body)
    except SeasonNotFoundError as error:
        raise not_found() from error
    return SeasonDTO.model_validate(season)


@router.post("/{season_id}/select-current", response_model=SeasonDTO)
async def select_current_season(
    season_id: uuid.UUID,
    account: CurrentAccount,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> SeasonDTO:
    try:
        season = await SeasonService(session).select_current(account, season_id)
    except SeasonNotFoundError as error:
        raise not_found() from error
    return SeasonDTO.model_validate(season)


@router.post(
    "/{season_id}/goals", response_model=GoalDTO, status_code=status.HTTP_201_CREATED
)
async def create_goal(
    season_id: uuid.UUID,
    body: GoalCreate,
    account: CurrentAccount,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> GoalDTO:
    try:
        goal = await SeasonService(session).create_goal(account, season_id, body)
    except SeasonNotFoundError as error:
        raise not_found() from error
    return GoalDTO.model_validate(goal)


@router.patch("/{season_id}/goals/{goal_id}", response_model=GoalDTO)
async def update_goal(
    season_id: uuid.UUID,
    goal_id: uuid.UUID,
    body: GoalUpdate,
    account: CurrentAccount,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> GoalDTO:
    try:
        goal = await SeasonService(session).update_goal(
            account, season_id, goal_id, body
        )
    except (SeasonNotFoundError, GoalNotFoundError) as error:
        raise not_found() from error
    return GoalDTO.model_validate(goal)
