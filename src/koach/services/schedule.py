"""Transactional schedule commands and account-local schedule views."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo

from sqlalchemy.exc import IntegrityError

from koach.dtos.schedule import (
    CorrectReplaced,
    CorrectSkipped,
    CorrectUnrecorded,
    CorrectWorkoutBody,
    HistoryDTO,
    HistoryEntry,
    PlannedHistoryEntry,
    PlannedRestDTO,
    PlannedWorkoutDTO,
    RecordReplaced,
    RecordSkipped,
    RecordWorkoutBody,
    ScheduleDay,
    TodayDTO,
    TrainingSessionDTO,
    UnplannedHistoryEntry,
    UnplannedSessionCreate,
    UnplannedSessionUpdate,
    UnplannedTrainingSessionDTO,
    WeekDTO,
)
from koach.dtos.seasons import GoalDTO, SeasonDetail, SeasonDTO
from koach.dtos.training import validate_performance
from koach.repositories.schedule import ScheduleRepository
from koach.repositories.seasons import SeasonRepository

if TYPE_CHECKING:
    import uuid
    from collections.abc import Callable

    from sqlalchemy.ext.asyncio import AsyncSession

    from koach.dtos.schedule import PlannedRestCreate, ScheduleWorkoutCreate
    from koach.models import Account, PlannedRestDay, PlannedWorkout, TrainingSession


class ScheduleNotFoundError(LookupError):
    pass


class ScheduleConflictError(ValueError):
    pass


class ScheduleInvalidError(ValueError):
    pass


def utc_now() -> datetime:
    return datetime.now(UTC)


class ScheduleService:
    def __init__(
        self, session: AsyncSession, *, clock: Callable[[], datetime] | None = None
    ) -> None:
        self.session = session
        self.schedule = ScheduleRepository(session)
        self.seasons = SeasonRepository(session)
        self.clock = clock or utc_now

    async def create_workout(
        self, account: Account, body: ScheduleWorkoutCreate
    ) -> PlannedWorkoutDTO:
        try:
            await self.schedule.lock_account(account.id)
            season = await self.schedule.get_season(account.id, body.season_id)
            if season is None:
                raise ScheduleNotFoundError
            if body.template_id is not None:
                template = await self.schedule.get_active_template(
                    account.id, body.template_id
                )
                if template is None:
                    raise ScheduleNotFoundError
                template_id = template.id
                name = template.name
                activity_type = template.activity_type
                prescription = template.prescription
            else:
                template_id = None
                assert body.name is not None
                assert body.activity_type is not None
                assert body.prescription is not None
                name = body.name
                activity_type = body.activity_type.value
                prescription = body.prescription
            if await self.schedule.get_rest_on(account.id, body.planned_on):
                raise ScheduleConflictError(
                    "remove planned rest before scheduling a workout"
                )
            plan = await self.schedule.create_workout(
                account.id,
                season_id=body.season_id,
                planned_on=body.planned_on,
                template_id=template_id,
                name=name,
                activity_type=activity_type,
                prescription=prescription,
            )
            result = self._workout_dto(plan, season.name)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise
        return result

    async def create_rest(
        self, account: Account, body: PlannedRestCreate
    ) -> PlannedRestDTO:
        try:
            await self.schedule.lock_account(account.id)
            season = await self.schedule.get_season(account.id, body.season_id)
            if season is None:
                raise ScheduleNotFoundError
            existing = await self.schedule.get_rest_on(account.id, body.planned_on)
            if existing is not None:
                if existing.season_id != body.season_id:
                    raise ScheduleConflictError(
                        "planned rest already belongs to a season"
                    )
                result = self._rest_dto(existing, season.name)
                await self.session.commit()
                return result
            if await self.schedule.has_workout_on(account.id, body.planned_on):
                raise ScheduleConflictError(
                    "remove planned workouts before marking planned rest"
                )
            rest = await self.schedule.create_rest(
                account.id, body.season_id, body.planned_on
            )
            result = self._rest_dto(rest, season.name)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise
        return result

    async def delete_workout(self, account: Account, plan_id: uuid.UUID) -> None:
        try:
            await self.schedule.lock_account(account.id)
            plan = await self.schedule.get_workout_for_update(account.id, plan_id)
            if plan is None:
                raise ScheduleNotFoundError
            if plan.outcome is not None or await self.schedule.has_session(plan.id):
                raise ScheduleConflictError("recorded workouts cannot be removed")
            await self.schedule.delete(plan)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise

    async def delete_rest(self, account: Account, rest_id: uuid.UUID) -> None:
        try:
            await self.schedule.lock_account(account.id)
            rest = await self.schedule.get_rest_for_update(account.id, rest_id)
            if rest is None:
                raise ScheduleNotFoundError
            await self.schedule.delete(rest)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise

    async def record_workout(
        self, account: Account, plan_id: uuid.UUID, body: RecordWorkoutBody
    ) -> PlannedWorkoutDTO:
        try:
            plan = await self.schedule.get_workout_for_update(account.id, plan_id)
            if plan is None:
                raise ScheduleNotFoundError
            actual = await self.schedule.get_training_session_for_plan(
                account.id, plan.id
            )
            if isinstance(body, RecordSkipped):
                if plan.outcome == body.outcome and plan.outcome_note == body.reason:
                    if actual is not None:
                        raise ScheduleConflictError("workout record is inconsistent")
                elif plan.outcome is not None or actual is not None:
                    raise ScheduleConflictError("workout is already recorded")
                else:
                    await self.schedule.record_outcome(plan, body.outcome, body.reason)
            else:
                activity_type = (
                    body.actual_activity_type.value
                    if isinstance(body, RecordReplaced)
                    else plan.activity_type
                )
                name = (
                    body.actual_name if isinstance(body, RecordReplaced) else plan.name
                )
                performance = self._performance(activity_type, body.performance)
                if plan.outcome is not None or actual is not None:
                    if not self._matches_recording(
                        plan,
                        actual,
                        body,
                        name=name,
                        activity_type=activity_type,
                        performance=performance,
                    ):
                        raise ScheduleConflictError("workout is already recorded")
                else:
                    try:
                        actual = await self.schedule.create_training_session(
                            body.session_id,
                            account.id,
                            season_id=plan.season_id,
                            planned_workout_id=plan.id,
                            performed_on=body.performed_on,
                            name=name,
                            activity_type=activity_type,
                            performance=performance,
                            note=body.note,
                        )
                    except IntegrityError as error:
                        if self._constraint_name(error) != "training_session_pkey":
                            raise
                        raise ScheduleConflictError(
                            "session ID is already in use"
                        ) from error
                    await self.schedule.record_outcome(plan, body.outcome, None)
            season = await self.schedule.get_season(account.id, plan.season_id)
            if season is None:
                raise ScheduleNotFoundError
            result = self._workout_dto(plan, season.name, actual)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise
        return result

    async def create_unplanned_session(
        self, account: Account, body: UnplannedSessionCreate
    ) -> UnplannedTrainingSessionDTO:
        try:
            await self.schedule.lock_account(account.id)
            season = await self.schedule.get_season(account.id, body.season_id)
            if season is None:
                raise ScheduleNotFoundError
            performance = self._performance(body.activity_type.value, body.performance)
            existing = await self.schedule.get_training_session(
                account.id, body.session_id
            )
            if existing is not None:
                if not self._matches_unplanned(existing, body, performance):
                    raise ScheduleConflictError("session ID is already in use")
                result = self._unplanned_dto(existing, season.name)
                await self.session.commit()
                return result
            try:
                actual = await self.schedule.create_training_session(
                    body.session_id,
                    account.id,
                    season_id=body.season_id,
                    planned_workout_id=None,
                    performed_on=body.performed_on,
                    name=body.name,
                    activity_type=body.activity_type.value,
                    performance=performance,
                    note=body.note,
                )
            except IntegrityError as error:
                if self._constraint_name(error) != "training_session_pkey":
                    raise
                raise ScheduleConflictError("session ID is already in use") from error
            result = self._unplanned_dto(actual, season.name)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise
        return result

    async def correct_workout(
        self, account: Account, plan_id: uuid.UUID, body: CorrectWorkoutBody
    ) -> PlannedWorkoutDTO:
        try:
            await self.schedule.lock_account(account.id)
            plan = await self.schedule.get_workout_for_update(account.id, plan_id)
            if plan is None:
                raise ScheduleNotFoundError
            actual = await self.schedule.get_training_session_for_plan_for_update(
                account.id, plan.id
            )
            if isinstance(body, (CorrectSkipped, CorrectUnrecorded)):
                if actual is not None:
                    if not body.discard_actual:
                        raise ScheduleConflictError(
                            "confirm discarding the existing actual session"
                        )
                    await self.schedule.delete_training_session(actual)
                    actual = None
                outcome = None if isinstance(body, CorrectUnrecorded) else body.outcome
                reason = body.reason if isinstance(body, CorrectSkipped) else None
                await self.schedule.record_outcome(plan, outcome, reason)
            else:
                activity_type = (
                    body.actual_activity_type.value
                    if isinstance(body, CorrectReplaced)
                    else plan.activity_type
                )
                name = (
                    body.actual_name if isinstance(body, CorrectReplaced) else plan.name
                )
                performance = self._performance(activity_type, body.performance)
                if actual is not None:
                    if body.session_id != actual.id:
                        raise ScheduleConflictError(
                            "existing session ID must be retained"
                        )
                    actual = await self.schedule.update_training_session(
                        actual,
                        performed_on=body.performed_on,
                        name=name,
                        activity_type=activity_type,
                        performance=performance,
                        note=body.note,
                    )
                else:
                    try:
                        actual = await self.schedule.create_training_session(
                            body.session_id,
                            account.id,
                            season_id=plan.season_id,
                            planned_workout_id=plan.id,
                            performed_on=body.performed_on,
                            name=name,
                            activity_type=activity_type,
                            performance=performance,
                            note=body.note,
                        )
                    except IntegrityError as error:
                        if self._constraint_name(error) != "training_session_pkey":
                            raise
                        raise ScheduleConflictError(
                            "session ID is already in use"
                        ) from error
                await self.schedule.record_outcome(plan, body.outcome, None)
            season = await self.schedule.get_season(account.id, plan.season_id)
            if season is None:
                raise ScheduleNotFoundError
            result = self._workout_dto(plan, season.name, actual)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise
        return result

    async def correct_unplanned_session(
        self,
        account: Account,
        session_id: uuid.UUID,
        body: UnplannedSessionUpdate,
    ) -> UnplannedTrainingSessionDTO:
        try:
            await self.schedule.lock_account(account.id)
            actual = await self.schedule.get_unplanned_session_for_update(
                account.id, session_id
            )
            if actual is None:
                raise ScheduleNotFoundError
            season = await self.schedule.get_season(account.id, actual.season_id)
            if season is None:
                raise ScheduleNotFoundError
            performance = self._performance(body.activity_type.value, body.performance)
            actual = await self.schedule.update_training_session(
                actual,
                performed_on=body.performed_on,
                name=body.name,
                activity_type=body.activity_type.value,
                performance=performance,
                note=body.note,
            )
            result = self._unplanned_dto(actual, season.name)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise
        return result

    async def today(self, account: Account) -> TodayDTO:
        await self.schedule.lock_account_for_read(account.id)
        local_date = self.clock().astimezone(ZoneInfo(account.time_zone)).date()
        current = await self._current_detail(account.id)
        days = await self._days(account.id, local_date, 1)
        return TodayDTO(local_date=local_date, current_season=current, day=days[0])

    async def week(self, account: Account, starts_on: date | None) -> WeekDTO:
        await self.schedule.lock_account_for_read(account.id)
        start = starts_on or self.clock().astimezone(ZoneInfo(account.time_zone)).date()
        days = await self._days(account.id, start, 7)
        return WeekDTO(
            starts_on=start,
            ends_on=start + timedelta(days=6),
            current_season=await self._current_detail(account.id),
            days=days,
        )

    async def history(
        self, account: Account, season_id: uuid.UUID | None = None
    ) -> HistoryDTO:
        await self.schedule.lock_account_for_read(account.id)
        if season_id is not None:
            season = await self.schedule.get_season(account.id, season_id)
            if season is None:
                raise ScheduleNotFoundError
        session_rows = await self.schedule.list_history_sessions(account.id, season_id)
        skip_rows = await self.schedule.list_history_skips(account.id, season_id)
        sortable: list[tuple[date, datetime, str, HistoryEntry]] = []
        for actual, season_name, plan in session_rows:
            if plan is None:
                entry = UnplannedHistoryEntry(
                    effective_on=actual.performed_on,
                    session=self._unplanned_dto(actual, season_name),
                )
            else:
                entry = PlannedHistoryEntry(
                    effective_on=actual.performed_on,
                    workout=self._workout_dto(plan, season_name, actual),
                )
            sortable.append(
                (actual.performed_on, actual.created_at, str(actual.id), entry)
            )
        for plan, season_name in skip_rows:
            entry = PlannedHistoryEntry(
                effective_on=plan.planned_on,
                workout=self._workout_dto(plan, season_name),
            )
            sortable.append((plan.planned_on, plan.created_at, str(plan.id), entry))
        sortable.sort(key=lambda item: item[:3], reverse=True)
        return HistoryDTO(entries=[item[3] for item in sortable])

    async def _current_detail(self, account_id: uuid.UUID) -> SeasonDetail | None:
        season = await self.seasons.get_current(account_id)
        if season is None:
            return None
        goals = await self.seasons.list_goals(account_id, season.id)
        return SeasonDetail(
            **SeasonDTO.model_validate(season).model_dump(),
            goals=[GoalDTO.model_validate(goal) for goal in goals],
        )

    async def _days(
        self, account_id: uuid.UUID, starts_on: date, count: int
    ) -> list[ScheduleDay]:
        ends_on = starts_on + timedelta(days=count - 1)
        workout_rows = await self.schedule.list_workouts(account_id, starts_on, ends_on)
        rest_rows = await self.schedule.list_rest(account_id, starts_on, ends_on)
        unplanned_rows = await self.schedule.list_unplanned_sessions(
            account_id, starts_on, ends_on
        )
        workouts: dict[date, list[PlannedWorkoutDTO]] = {}
        for plan, season_name, actual in workout_rows:
            workouts.setdefault(plan.planned_on, []).append(
                self._workout_dto(plan, season_name, actual)
            )
        rests = {
            rest.planned_on: self._rest_dto(rest, season_name)
            for rest, season_name in rest_rows
        }
        unplanned: dict[date, list[UnplannedTrainingSessionDTO]] = {}
        for actual, season_name in unplanned_rows:
            unplanned.setdefault(actual.performed_on, []).append(
                self._unplanned_dto(actual, season_name)
            )
        return [
            ScheduleDay(
                date=day,
                planned_workouts=workouts.get(day, []),
                planned_rest=rests.get(day),
                unplanned_sessions=unplanned.get(day, []),
            )
            for offset in range(count)
            for day in [starts_on + timedelta(days=offset)]
        ]

    @staticmethod
    def _workout_dto(
        plan: PlannedWorkout,
        season_name: str,
        actual: TrainingSession | None = None,
    ) -> PlannedWorkoutDTO:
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
            actual_session=(
                TrainingSessionDTO.model_validate(actual)
                if actual is not None
                else None
            ),
        )

    @staticmethod
    def _matches_recording(
        plan: PlannedWorkout,
        actual: TrainingSession | None,
        body: RecordWorkoutBody,
        *,
        name: str,
        activity_type: str,
        performance: dict[str, object],
    ) -> bool:
        return (
            actual is not None
            and not isinstance(body, RecordSkipped)
            and plan.outcome == body.outcome
            and plan.outcome_note is None
            and actual.id == body.session_id
            and actual.performed_on == body.performed_on
            and actual.name == name
            and actual.activity_type == activity_type
            and actual.performance == performance
            and actual.note == body.note
        )

    @staticmethod
    def _constraint_name(error: IntegrityError) -> str | None:
        cause = getattr(error.orig, "__cause__", None)
        return getattr(cause, "constraint_name", None)

    @staticmethod
    def _performance(
        activity_type: str, performance: dict[str, object] | None
    ) -> dict[str, object]:
        data = performance
        if data is None:
            data = {"schema_version": 1}
            if activity_type == "strength":
                data["exercises"] = []
        try:
            return validate_performance(activity_type, data).to_storage()
        except ValueError as error:
            raise ScheduleInvalidError(str(error)) from error

    @staticmethod
    def _matches_unplanned(
        actual: TrainingSession,
        body: UnplannedSessionCreate,
        performance: dict[str, object],
    ) -> bool:
        return (
            actual.planned_workout_id is None
            and actual.season_id == body.season_id
            and actual.performed_on == body.performed_on
            and actual.name == body.name
            and actual.activity_type == body.activity_type.value
            and actual.performance == performance
            and actual.note == body.note
        )

    @staticmethod
    def _unplanned_dto(
        actual: TrainingSession, season_name: str
    ) -> UnplannedTrainingSessionDTO:
        return UnplannedTrainingSessionDTO(
            **TrainingSessionDTO.model_validate(actual).model_dump(),
            season_id=actual.season_id,
            season_name=season_name,
        )

    @staticmethod
    def _rest_dto(rest: PlannedRestDay, season_name: str) -> PlannedRestDTO:
        return PlannedRestDTO(
            id=rest.id,
            season_id=rest.season_id,
            season_name=season_name,
            planned_on=rest.planned_on,
        )
