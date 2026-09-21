# ruff: noqa: F811 -- imported pytest fixtures are intentionally injected by name.
from __future__ import annotations

import asyncio
import copy
import uuid
from datetime import UTC, date, datetime

import pytest
from pydantic import TypeAdapter
from sqlalchemy import func, select

from koach import db
from koach.dtos.schedule import RecordWorkoutBody
from koach.models import Account, HealthSeason, PlannedWorkout, TrainingSession
from koach.repositories.schedule import ScheduleRepository
from koach.services.schedule import ScheduleService
from tests.integration.test_seasons_api import (  # noqa: F401
    client,
    create_season,
    season_app,
    sign_in,
)

record_adapter = TypeAdapter(RecordWorkoutBody)


async def create_plan(
    client,
    season_id: object,
    *,
    planned_on: str = "2026-09-21",
    name: str = "Strength A",
    activity_type: str = "strength",
) -> dict[str, object]:
    prescription = (
        {
            "schema_version": 1,
            "duration_minutes": 50,
            "exercises": [
                {
                    "name": "Squat",
                    "sets": [
                        {
                            "reps": 5,
                            "load": {
                                "value": "100.500",
                                "unit": "lb",
                                "basis": "per_hand",
                            },
                        }
                    ],
                }
            ],
        }
        if activity_type == "strength"
        else {
            "schema_version": 1,
            "duration_minutes": 45,
            "distance": {"value": "12.250", "unit": "mi"},
        }
    )
    response = await client.post(
        "/api/v1/schedule/workouts",
        json={
            "season_id": season_id,
            "planned_on": planned_on,
            "name": name,
            "activity_type": activity_type,
            "prescription": prescription,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("outcome", "plan_type", "payload_extra", "expected_actual"),
    [
        (
            "completed",
            "strength",
            {"duration_minutes": 35, "note": "  Felt controlled.  "},
            (
                "Strength A",
                "strength",
                {"schema_version": 1, "exercises": [], "duration_minutes": 35},
                "Felt controlled.",
            ),
        ),
        (
            "partial",
            "ride",
            {"note": "   "},
            ("Easy ride", "ride", {"schema_version": 1}, None),
        ),
        ("skipped", "ride", {"reason": "  Needed recovery. "}, None),
        (
            "replaced",
            "strength",
            {
                "actual_name": "  Lunch ride ",
                "actual_activity_type": "ride",
                "duration_minutes": 25,
                "note": "Outside instead.",
            },
            (
                "Lunch ride",
                "ride",
                {"schema_version": 1, "duration_minutes": 25},
                "Outside instead.",
            ),
        ),
    ],
    ids=["completed", "partial", "skipped", "replaced"],
)
async def test_all_outcomes_preserve_plan_and_persist_only_explicit_actuals(
    client,
    monkeypatch,
    outcome,
    plan_type,
    payload_extra,
    expected_actual,
) -> None:
    await sign_in(client, monkeypatch)
    monkeypatch.setattr(
        "koach.services.schedule.utc_now",
        lambda: datetime(2026, 9, 21, 12, tzinfo=UTC),
    )
    season = await create_season(client, name="2026 focus", starts_on="2026-01-01")
    plan = await create_plan(
        client,
        season["id"],
        name="Strength A" if plan_type == "strength" else "Easy ride",
        activity_type=plan_type,
    )
    tomorrow = await create_plan(
        client,
        season["id"],
        planned_on="2026-09-22",
        name="Tomorrow ride",
        activity_type="ride",
    )
    original = copy.deepcopy(plan)
    payload = {"outcome": outcome, **payload_extra}
    if outcome != "skipped":
        payload.update(
            session_id=str(uuid.uuid4()),
            performed_on="2026-09-23",
        )

    response = await client.post(
        f"/api/v1/schedule/workouts/{plan['id']}/record", json=payload
    )

    assert response.status_code == 200, response.text
    recorded = response.json()
    assert recorded["outcome"] == outcome
    assert {
        key: recorded[key]
        for key in (
            "id",
            "season_id",
            "season_name",
            "template_id",
            "planned_on",
            "name",
            "activity_type",
            "prescription",
        )
    } == {
        key: original[key]
        for key in (
            "id",
            "season_id",
            "season_name",
            "template_id",
            "planned_on",
            "name",
            "activity_type",
            "prescription",
        )
    }
    if outcome == "skipped":
        assert recorded["outcome_note"] == "Needed recovery."
        assert recorded["actual_session"] is None
    else:
        actual_name, actual_type, performance, note = expected_actual
        assert recorded["outcome_note"] is None
        assert recorded["actual_session"] == {
            "id": payload["session_id"],
            "performed_on": "2026-09-23",
            "name": actual_name,
            "activity_type": actual_type,
            "performance": performance,
            "note": note,
        }
        assert "distance" not in performance
        assert not any(
            "load" in actual_set
            for exercise in performance.get("exercises", [])
            for actual_set in exercise["sets"]
        )

    replay_payload = copy.deepcopy(payload)
    if outcome == "partial":
        replay_payload["note"] = None
    replay = await client.post(
        f"/api/v1/schedule/workouts/{plan['id']}/record", json=replay_payload
    )
    assert replay.status_code == 200
    assert replay.json() == recorded

    week = (await client.get("/api/v1/week?starts_on=2026-09-21")).json()
    persisted = week["days"][0]["planned_workouts"][0]
    assert persisted == recorded
    today = (await client.get("/api/v1/today")).json()
    assert today["day"]["planned_workouts"][0] == recorded
    assert week["days"][1]["planned_workouts"][0]["id"] == tomorrow["id"]
    assert week["days"][1]["planned_workouts"][0]["outcome"] is None
    assert week["days"][1]["planned_workouts"][0]["actual_session"] is None
    async with db.async_session() as session:
        account_id = await session.scalar(select(Account.id))
        assert account_id is not None
        saved_plan = await session.get(PlannedWorkout, uuid.UUID(str(plan["id"])))
        assert saved_plan is not None
        assert (
            saved_plan.template_id,
            saved_plan.season_id,
            saved_plan.planned_on,
            saved_plan.name,
            saved_plan.activity_type,
            saved_plan.prescription,
        ) == (
            None,
            uuid.UUID(str(season["id"])),
            date(2026, 9, 21),
            original["name"],
            original["activity_type"],
            original["prescription"],
        )
        sessions = list(
            await session.scalars(
                select(TrainingSession).where(TrainingSession.account_id == account_id)
            )
        )
        assert len(sessions) == (0 if outcome == "skipped" else 1)
        if outcome != "skipped":
            saved_actual = sessions[0]
            actual_name, actual_type, performance, note = expected_actual
            assert (
                saved_actual.id,
                saved_actual.account_id,
                saved_actual.season_id,
                saved_actual.planned_workout_id,
                saved_actual.performed_on,
                saved_actual.name,
                saved_actual.activity_type,
                saved_actual.performance,
                saved_actual.note,
            ) == (
                uuid.UUID(str(payload["session_id"])),
                account_id,
                uuid.UUID(str(season["id"])),
                uuid.UUID(str(plan["id"])),
                date(2026, 9, 23),
                actual_name,
                actual_type,
                performance,
                note,
            )


@pytest.mark.anyio
async def test_identical_retry_returns_saved_result_and_conflicts_never_correct(
    client, monkeypatch
) -> None:
    await sign_in(client, monkeypatch)
    season = await create_season(client, name="Retry", starts_on="2026-01-01")
    plan = await create_plan(client, season["id"], activity_type="ride", name="Ride")
    session_id = str(uuid.uuid4())
    first_payload = {
        "outcome": "partial",
        "session_id": session_id,
        "performed_on": "2026-09-22",
        "duration_minutes": 20,
        "note": "  Windy. ",
    }
    first = await client.post(
        f"/api/v1/schedule/workouts/{plan['id']}/record", json=first_payload
    )
    assert first.status_code == 200, first.text
    identical = await client.post(
        f"/api/v1/schedule/workouts/{plan['id']}/record",
        json={**first_payload, "note": "Windy."},
    )
    assert identical.status_code == 200
    assert identical.json() == first.json()

    for conflicting in [
        {**first_payload, "duration_minutes": 21},
        {**first_payload, "session_id": str(uuid.uuid4())},
        {**first_payload, "performed_on": "2026-09-23"},
        {**first_payload, "note": "Calm."},
        {**first_payload, "outcome": "completed"},
    ]:
        response = await client.post(
            f"/api/v1/schedule/workouts/{plan['id']}/record", json=conflicting
        )
        assert response.status_code == 409
        assert "already recorded" in response.json()["detail"]
    discard_attempt = await client.post(
        f"/api/v1/schedule/workouts/{plan['id']}/record",
        json={"outcome": "skipped", "reason": "Actually skipped"},
    )
    assert discard_attempt.status_code == 409
    assert "already recorded" in discard_attempt.json()["detail"]

    another = await create_plan(
        client,
        season["id"],
        planned_on="2026-09-23",
        activity_type="ride",
        name="Another ride",
    )
    reused_id = await client.post(
        f"/api/v1/schedule/workouts/{another['id']}/record",
        json={
            **first_payload,
            "performed_on": "2026-09-23",
        },
    )
    assert reused_id.status_code == 409
    assert reused_id.json()["detail"] == "session ID is already in use"

    async with db.async_session() as session:
        saved_plan = await session.get(PlannedWorkout, uuid.UUID(str(plan["id"])))
        saved_session = await session.get(TrainingSession, uuid.UUID(session_id))
        assert saved_plan is not None and saved_session is not None
        assert saved_plan.outcome == "partial"
        assert saved_session.performance == {
            "schema_version": 1,
            "duration_minutes": 20,
        }
        assert saved_session.note == "Windy."
        assert (
            await session.scalar(select(func.count()).select_from(TrainingSession)) == 1
        )


@pytest.mark.anyio
async def test_replacement_and_skip_conflicts_preserve_first_saved_tuple(
    client, monkeypatch
) -> None:
    await sign_in(client, monkeypatch)
    season = await create_season(client, name="Conflicts", starts_on="2026-01-01")
    replacement_plan = await create_plan(client, season["id"])
    replacement = {
        "outcome": "replaced",
        "session_id": str(uuid.uuid4()),
        "performed_on": "2026-09-22",
        "actual_name": "Easy ride",
        "actual_activity_type": "ride",
        "duration_minutes": 25,
        "note": "Outside.",
    }
    saved_replacement = await client.post(
        f"/api/v1/schedule/workouts/{replacement_plan['id']}/record",
        json=replacement,
    )
    assert saved_replacement.status_code == 200
    for changed in [
        {**replacement, "actual_name": "Hard ride"},
        {**replacement, "actual_activity_type": "walk"},
    ]:
        conflict = await client.post(
            f"/api/v1/schedule/workouts/{replacement_plan['id']}/record",
            json=changed,
        )
        assert conflict.status_code == 409
        assert (await client.get("/api/v1/week?starts_on=2026-09-21")).json()["days"][
            0
        ]["planned_workouts"][0] == saved_replacement.json()

    skipped_plan = await create_plan(
        client,
        season["id"],
        planned_on="2026-09-23",
        activity_type="ride",
        name="Skip me",
    )
    saved_skip = await client.post(
        f"/api/v1/schedule/workouts/{skipped_plan['id']}/record",
        json={"outcome": "skipped", "reason": "Recovery"},
    )
    assert saved_skip.status_code == 200
    assert (
        await client.post(
            f"/api/v1/schedule/workouts/{skipped_plan['id']}/record",
            json={"outcome": "skipped", "reason": "Travel"},
        )
    ).status_code == 409
    assert (
        await client.post(
            f"/api/v1/schedule/workouts/{skipped_plan['id']}/record",
            json={
                "outcome": "completed",
                "session_id": str(uuid.uuid4()),
                "performed_on": "2026-09-23",
            },
        )
    ).status_code == 409
    persisted_skip = (await client.get("/api/v1/week?starts_on=2026-09-23")).json()[
        "days"
    ][0]["planned_workouts"][0]
    assert persisted_skip == saved_skip.json()
    assert persisted_skip["actual_session"] is None


@pytest.mark.anyio
async def test_record_route_is_private_and_owner_scoped(client, monkeypatch) -> None:
    inaccessible_id = uuid.uuid4()
    assert (
        await client.post(
            f"/api/v1/schedule/workouts/{inaccessible_id}/record",
            json={"outcome": "skipped", "reason": "No"},
        )
    ).status_code == 401
    await sign_in(client, monkeypatch)
    async with db.async_session() as session:
        foreign = Account(
            auth_issuer="https://recording.example",
            auth_subject="foreign",
            time_zone="UTC",
        )
        session.add(foreign)
        await session.flush()
        foreign_season = HealthSeason(
            account_id=foreign.id, name="Hidden", starts_on=date(2026, 1, 1)
        )
        session.add(foreign_season)
        await session.flush()
        foreign_plan = PlannedWorkout(
            account_id=foreign.id,
            season_id=foreign_season.id,
            planned_on=date(2026, 9, 21),
            name="Hidden ride",
            activity_type="ride",
            prescription={"schema_version": 1},
        )
        session.add(foreign_plan)
        await session.commit()

    for plan_id in (uuid.uuid4(), foreign_plan.id):
        response = await client.post(
            f"/api/v1/schedule/workouts/{plan_id}/record",
            json={"outcome": "skipped", "reason": "No"},
        )
        assert response.status_code == 404
    week = (await client.get("/api/v1/week?starts_on=2026-09-21")).json()
    assert "Hidden" not in str(week)
    async with db.async_session() as fresh:
        unchanged = await fresh.get(PlannedWorkout, foreign_plan.id)
        assert unchanged is not None
        assert unchanged.outcome is None and unchanged.outcome_note is None
        assert (
            await fresh.scalar(
                select(func.count())
                .select_from(TrainingSession)
                .where(TrainingSession.planned_workout_id == foreign_plan.id)
            )
            == 0
        )


@pytest.mark.anyio
async def test_plan_lock_serializes_competing_first_saves(client, monkeypatch) -> None:
    await sign_in(client, monkeypatch)
    season = await create_season(client, name="Race", starts_on="2026-01-01")
    plan = await create_plan(client, season["id"], activity_type="ride", name="Ride")
    plan_id = uuid.UUID(str(plan["id"]))
    first_id, second_id = uuid.uuid4(), uuid.uuid4()
    attempts = 0
    both_attempted = asyncio.Event()
    original_lock = ScheduleRepository.get_workout_for_update

    async def observed_lock(self, account_id, requested_plan_id):
        nonlocal attempts
        attempts += 1
        if attempts == 2:
            both_attempted.set()
        return await original_lock(self, account_id, requested_plan_id)

    monkeypatch.setattr(ScheduleRepository, "get_workout_for_update", observed_lock)
    async with db.async_session() as blocker:
        locked = await blocker.scalar(
            select(PlannedWorkout).where(PlannedWorkout.id == plan_id).with_for_update()
        )
        assert locked is not None
        calls = [
            asyncio.create_task(
                client.post(
                    f"/api/v1/schedule/workouts/{plan_id}/record",
                    json={
                        "outcome": "completed",
                        "session_id": str(session_id),
                        "performed_on": "2026-09-21",
                    },
                )
            )
            for session_id in (first_id, second_id)
        ]
        await asyncio.wait_for(both_attempted.wait(), timeout=1)
        assert all(not call.done() for call in calls)
        await blocker.commit()
        responses = await asyncio.gather(*calls)

    assert sorted(response.status_code for response in responses) == [200, 409]
    async with db.async_session() as session:
        saved = await session.get(PlannedWorkout, plan_id)
        assert saved is not None and saved.outcome == "completed"
        assert (
            await session.scalar(
                select(func.count())
                .select_from(TrainingSession)
                .where(TrainingSession.planned_workout_id == plan_id)
            )
            == 1
        )


@pytest.mark.anyio
async def test_concurrent_cross_plan_session_id_collision_returns_conflict(
    client, monkeypatch
) -> None:
    await sign_in(client, monkeypatch)
    season = await create_season(client, name="ID race", starts_on="2026-01-01")
    plans = [
        await create_plan(
            client,
            season["id"],
            planned_on=planned_on,
            activity_type="ride",
            name=name,
        )
        for planned_on, name in [
            ("2026-09-21", "First ride"),
            ("2026-09-22", "Second ride"),
        ]
    ]
    shared_id = uuid.uuid4()
    checks = 0
    both_checked = asyncio.Event()
    original_get = ScheduleRepository.get_training_session_by_id

    async def synchronize_empty_checks(self, session_id):
        nonlocal checks
        found = await original_get(self, session_id)
        checks += 1
        if checks == 2:
            both_checked.set()
        await both_checked.wait()
        return found

    monkeypatch.setattr(
        ScheduleRepository, "get_training_session_by_id", synchronize_empty_checks
    )
    responses = await asyncio.gather(
        *[
            client.post(
                f"/api/v1/schedule/workouts/{plan['id']}/record",
                json={
                    "outcome": "completed",
                    "session_id": str(shared_id),
                    "performed_on": plan["planned_on"],
                },
            )
            for plan in plans
        ]
    )
    assert sorted(response.status_code for response in responses) == [200, 409]
    assert (
        next(response for response in responses if response.status_code == 409).json()[
            "detail"
        ]
        == "session ID is already in use"
    )

    async with db.async_session() as fresh:
        saved_plans = [
            await fresh.get(PlannedWorkout, uuid.UUID(str(plan["id"])))
            for plan in plans
        ]
        assert sorted(plan.outcome or "unrecorded" for plan in saved_plans if plan) == [
            "completed",
            "unrecorded",
        ]
        assert (
            await fresh.scalar(select(func.count()).select_from(TrainingSession)) == 1
        )
        saved_session = await fresh.get(TrainingSession, shared_id)
        assert saved_session is not None
        loser = next(plan for plan in saved_plans if plan and plan.outcome is None)
        assert saved_session.planned_workout_id != loser.id


@pytest.mark.anyio
async def test_late_session_failure_rolls_back_plan_and_session(
    client, monkeypatch
) -> None:
    await sign_in(client, monkeypatch)
    season = await create_season(client, name="Rollback", starts_on="2026-01-01")
    plan = await create_plan(client, season["id"], activity_type="ride", name="Ride")
    async with db.async_session() as setup:
        account_id = await setup.scalar(select(Account.id))
        assert account_id is not None
    original_record = ScheduleRepository.record_outcome

    async def fail_after_both_flushes(self, *args, **kwargs):
        await original_record(self, *args, **kwargs)
        raise RuntimeError("synthetic failure after both writes")

    monkeypatch.setattr(ScheduleRepository, "record_outcome", fail_after_both_flushes)
    body = record_adapter.validate_python(
        {
            "outcome": "completed",
            "session_id": str(uuid.uuid4()),
            "performed_on": "2026-09-21",
            "duration_minutes": 30,
        }
    )
    with pytest.raises(RuntimeError, match="synthetic failure after both writes"):
        async with db.async_session() as session:
            account = await session.get(Account, account_id)
            assert account is not None
            await ScheduleService(session).record_workout(
                account, uuid.UUID(str(plan["id"])), body
            )

    async with db.async_session() as fresh:
        saved = await fresh.get(PlannedWorkout, uuid.UUID(str(plan["id"])))
        assert saved is not None
        assert saved.outcome is None and saved.outcome_note is None
        assert (
            await fresh.scalar(select(func.count()).select_from(TrainingSession)) == 0
        )
