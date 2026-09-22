"""Authenticated owner routes for schedule commands and Today/Week views."""

import uuid  # noqa: TC003
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession  # noqa: TC002

from koach.db import get_session
from koach.dependencies import CurrentAccount
from koach.dtos.schedule import (
    CorrectWorkoutBody,
    HistoryDTO,
    PlannedRestCreate,
    PlannedRestDTO,
    PlannedWorkoutDTO,
    RecordWorkoutBody,
    ScheduleWorkoutCreate,
    TodayDTO,
    UnplannedSessionCreate,
    UnplannedSessionUpdate,
    UnplannedTrainingSessionDTO,
    WeekDTO,
    WeekQuery,
)
from koach.services.schedule import (
    ScheduleConflictError,
    ScheduleInvalidError,
    ScheduleNotFoundError,
    ScheduleService,
)

router = APIRouter(prefix="/api/v1", tags=["schedule"])


def not_found() -> HTTPException:
    return HTTPException(status_code=404, detail="schedule resource not found")


def conflict(error: ScheduleConflictError) -> HTTPException:
    return HTTPException(status_code=409, detail=str(error))


def invalid(error: ScheduleInvalidError) -> HTTPException:
    return HTTPException(status_code=422, detail=str(error))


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
        return await service.create_workout(account, body)
    except ScheduleNotFoundError as error:
        raise not_found() from error
    except ScheduleConflictError as error:
        raise conflict(error) from error


@router.post(
    "/training/sessions",
    response_model=UnplannedTrainingSessionDTO,
    status_code=status.HTTP_201_CREATED,
)
async def create_unplanned_session(
    body: UnplannedSessionCreate,
    account: CurrentAccount,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> UnplannedTrainingSessionDTO:
    try:
        return await ScheduleService(session).create_unplanned_session(account, body)
    except ScheduleNotFoundError as error:
        raise not_found() from error
    except ScheduleConflictError as error:
        raise conflict(error) from error
    except ScheduleInvalidError as error:
        raise invalid(error) from error


@router.patch(
    "/training/sessions/{session_id}",
    response_model=UnplannedTrainingSessionDTO,
)
async def correct_unplanned_session(
    session_id: uuid.UUID,
    body: UnplannedSessionUpdate,
    account: CurrentAccount,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> UnplannedTrainingSessionDTO:
    try:
        return await ScheduleService(session).correct_unplanned_session(
            account, session_id, body
        )
    except ScheduleNotFoundError as error:
        raise not_found() from error
    except ScheduleInvalidError as error:
        raise invalid(error) from error


@router.post(
    "/schedule/workouts/{plan_id}/record",
    response_model=PlannedWorkoutDTO,
)
async def record_workout(
    plan_id: uuid.UUID,
    body: RecordWorkoutBody,
    account: CurrentAccount,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> PlannedWorkoutDTO:
    try:
        return await ScheduleService(session).record_workout(account, plan_id, body)
    except ScheduleNotFoundError as error:
        raise not_found() from error
    except ScheduleConflictError as error:
        raise conflict(error) from error
    except ScheduleInvalidError as error:
        raise invalid(error) from error


@router.patch(
    "/schedule/workouts/{plan_id}/record",
    response_model=PlannedWorkoutDTO,
)
async def correct_workout(
    plan_id: uuid.UUID,
    body: CorrectWorkoutBody,
    account: CurrentAccount,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> PlannedWorkoutDTO:
    try:
        return await ScheduleService(session).correct_workout(account, plan_id, body)
    except ScheduleNotFoundError as error:
        raise not_found() from error
    except ScheduleConflictError as error:
        raise conflict(error) from error
    except ScheduleInvalidError as error:
        raise invalid(error) from error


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
        return await service.create_rest(account, body)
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
    query: Annotated[WeekQuery, Query()],
) -> WeekDTO:
    return await ScheduleService(session).week(account, query.starts_on)


@router.get("/history", response_model=HistoryDTO)
async def get_history(
    account: CurrentAccount,
    session: Annotated[AsyncSession, Depends(get_session)],
    season_id: uuid.UUID | None = None,
) -> HistoryDTO:
    try:
        return await ScheduleService(session).history(account, season_id)
    except ScheduleNotFoundError as error:
        raise not_found() from error
