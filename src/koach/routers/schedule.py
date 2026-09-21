"""Authenticated owner routes for schedule commands and Today/Week views."""

import uuid  # noqa: TC003
from datetime import date  # noqa: TC003
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession  # noqa: TC002

from koach.db import get_session
from koach.dependencies import CurrentAccount
from koach.dtos.schedule import (
    PlannedRestCreate,
    PlannedRestDTO,
    PlannedWorkoutDTO,
    ScheduleWorkoutCreate,
    TodayDTO,
    WeekDTO,
)
from koach.models import PlannedWorkout
from koach.services.schedule import (
    ScheduleConflictError,
    ScheduleNotFoundError,
    ScheduleService,
)

router = APIRouter(prefix="/api/v1", tags=["schedule"])


def not_found() -> HTTPException:
    return HTTPException(status_code=404, detail="schedule resource not found")


def conflict(error: ScheduleConflictError) -> HTTPException:
    return HTTPException(status_code=409, detail=str(error))


def workout_dto(plan: PlannedWorkout, season_name: str) -> PlannedWorkoutDTO:
    return PlannedWorkoutDTO(
        id=plan.id,
        season_id=plan.season_id,
        season_name=season_name,
        template_id=plan.template_id,
        planned_on=plan.planned_on,
        name=plan.name,
        activity_type=plan.activity_type,
        prescription=plan.prescription,
        outcome=plan.outcome,
        outcome_note=plan.outcome_note,
    )


@router.post(
    "/schedule/workouts",
    response_model=PlannedWorkoutDTO,
    status_code=status.HTTP_201_CREATED,
)
async def create_workout(
    body: ScheduleWorkoutCreate,
    account: CurrentAccount,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> PlannedWorkoutDTO:
    service = ScheduleService(session)
    try:
        plan = await service.create_workout(account, body)
        season = await service.schedule.get_season(account.id, plan.season_id)
        assert season is not None
        return workout_dto(plan, season.name)
    except ScheduleNotFoundError as error:
        raise not_found() from error
    except ScheduleConflictError as error:
        raise conflict(error) from error


@router.post(
    "/schedule/rest",
    response_model=PlannedRestDTO,
    status_code=status.HTTP_201_CREATED,
)
async def create_rest(
    body: PlannedRestCreate,
    account: CurrentAccount,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> PlannedRestDTO:
    service = ScheduleService(session)
    try:
        rest = await service.create_rest(account, body)
        season = await service.schedule.get_season(account.id, rest.season_id)
        assert season is not None
        return PlannedRestDTO(
            id=rest.id,
            season_id=rest.season_id,
            season_name=season.name,
            planned_on=rest.planned_on,
        )
    except ScheduleNotFoundError as error:
        raise not_found() from error
    except ScheduleConflictError as error:
        raise conflict(error) from error


@router.delete("/schedule/workouts/{plan_id}", status_code=204)
async def delete_workout(
    plan_id: uuid.UUID,
    account: CurrentAccount,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> Response:
    try:
        await ScheduleService(session).delete_workout(account, plan_id)
    except ScheduleNotFoundError as error:
        raise not_found() from error
    except ScheduleConflictError as error:
        raise conflict(error) from error
    return Response(status_code=204)


@router.delete("/schedule/rest/{rest_id}", status_code=204)
async def delete_rest(
    rest_id: uuid.UUID,
    account: CurrentAccount,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> Response:
    try:
        await ScheduleService(session).delete_rest(account, rest_id)
    except ScheduleNotFoundError as error:
        raise not_found() from error
    return Response(status_code=204)


@router.get("/today", response_model=TodayDTO)
async def get_today(
    account: CurrentAccount,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> TodayDTO:
    return await ScheduleService(session).today(account)


@router.get("/week", response_model=WeekDTO)
async def get_week(
    account: CurrentAccount,
    session: Annotated[AsyncSession, Depends(get_session)],
    starts_on: Annotated[date | None, Query()] = None,
) -> WeekDTO:
    return await ScheduleService(session).week(account, starts_on)
