# ruff: noqa: F811 -- imported pytest fixtures are intentionally injected by name.
from __future__ import annotations

import asyncio
import copy
import uuid
from datetime import UTC, date, datetime
from typing import Any

import pytest
from sqlalchemy import func, select

from koach import db
from koach.dtos.schedule import UnplannedSessionCreate
from koach.models import Account, HealthSeason, PlannedWorkout, TrainingSession
from koach.repositories.schedule import ScheduleRepository
from koach.services.schedule import ScheduleService
from tests.integration.test_recording_api import create_plan
from tests.integration.test_seasons_api import (  # noqa: F401
    client,
    create_season,
    season_app,
    sign_in,
)


def ride_body(
    season_id: object,
    session_id: uuid.UUID,
    *,
    performed_on: str = "2026-09-21",
    name: str = "Morning ride",
    distance: str = "6.500",
) -> dict[str, object]:
    return {
        "session_id": str(session_id),
        "season_id": str(season_id),
        "performed_on": performed_on,
        "name": name,
        "activity_type": "ride",
        "performance": {
            "schema_version": 1,
            "duration_minutes": 25,
            "distance": {"value": distance, "unit": "km"},
        },
        "note": "  Cool morning. ",
    }


@pytest.mark.anyio
async def test_planned_partial_round_trips_different_strength_work_and_exact_values(
    client, monkeypatch
) -> None:
    await sign_in(client, monkeypatch)
    season = await create_season(client, name="Strength", starts_on="2026-01-01")
    plan = await create_plan(client, season["id"])
    original = copy.deepcopy(plan["prescription"])
    performance = {
        "schema_version": 1,
        "duration_minutes": 37,
        "exercises": [
            {
                "name": "Front squat",
                "sets": [
                    {
                        "reps": 4,
                        "load": {
                            "value": "80.250",
                            "unit": "kg",
                            "basis": "total",
                        },
                    },
                    {"load": {"value": "0.000", "unit": "lb", "basis": "per_hand"}},
                ],
            },
            {"name": "Carry", "sets": [{"reps": 12}]},
        ],
    }

    response = await client.post(
        f"/api/v1/schedule/workouts/{plan['id']}/record",
        json={
            "outcome": "partial",
            "session_id": str(uuid.uuid4()),
            "performed_on": "2026-09-22",
            "performance": performance,
            "note": "Changed the work.",
        },
    )

    assert response.status_code == 200, response.text
    recorded = response.json()
    assert recorded["prescription"] == original
    assert recorded["actual_session"]["performance"] == performance
    assert (
        recorded["actual_session"]["performance"]["exercises"][0]["name"]
        == "Front squat"
    )
    persisted = (await client.get("/api/v1/week?starts_on=2026-09-21")).json()
    assert persisted["days"][0]["planned_workouts"][0] == recorded


@pytest.mark.anyio
async def test_planned_detailed_strength_retry_compares_complete_normalized_performance(
    client, monkeypatch
) -> None:
    await sign_in(client, monkeypatch)
    season = await create_season(client, name="Detailed retry", starts_on="2026-01-01")
    plan = await create_plan(client, season["id"])
    session_id = uuid.uuid4()
    performance: dict[str, Any] = {
        "schema_version": 1,
        "duration_minutes": 37,
        "exercises": [
            {
                "name": "  Front squat  ",
                "sets": [
                    {
                        "reps": 4,
                        "load": {
                            "value": "80.250",
                            "unit": "kg",
                            "basis": "total",
                        },
                    },
                    {"load": {"value": "0.000", "unit": "lb", "basis": "per_hand"}},
                ],
            },
            {"name": "Carry", "sets": [{"reps": 12}]},
        ],
    }
    body: dict[str, Any] = {
        "outcome": "partial",
        "session_id": str(session_id),
        "performed_on": "2026-09-22",
        "performance": performance,
        "note": "  Controlled work.  ",
    }

    first = await client.post(
        f"/api/v1/schedule/workouts/{plan['id']}/record", json=body
    )
    assert first.status_code == 200, first.text
    normalized = copy.deepcopy(body)
    normalized["performance"]["exercises"][0]["name"] = "Front squat"
    normalized["note"] = "Controlled work."
    replay = await client.post(
        f"/api/v1/schedule/workouts/{plan['id']}/record", json=normalized
    )
    assert replay.status_code == 200, replay.text
    assert replay.json() == first.json()

    expected_performance = first.json()["actual_session"]["performance"]
    expected_prescription = copy.deepcopy(plan["prescription"])

    async def assert_saved_unchanged() -> None:
        async with db.async_session() as fresh:
            saved = await fresh.get(TrainingSession, session_id)
            saved_plan = await fresh.get(PlannedWorkout, uuid.UUID(str(plan["id"])))
            assert saved is not None
            assert saved_plan is not None
            assert (
                saved.id,
                saved.planned_workout_id,
                saved.performed_on,
                saved.name,
                saved.activity_type,
                copy.deepcopy(saved.performance),
                saved.note,
            ) == (
                session_id,
                uuid.UUID(str(plan["id"])),
                date(2026, 9, 22),
                "Strength A",
                "strength",
                expected_performance,
                "Controlled work.",
            )
            assert saved_plan.outcome == "partial"
            assert saved_plan.prescription == expected_prescription
            assert (
                await fresh.scalar(select(func.count()).select_from(TrainingSession))
                == 1
            )

    mutations: list[dict[str, Any]] = []
    reordered = copy.deepcopy(normalized)
    reordered["performance"]["exercises"].reverse()
    mutations.append(reordered)
    exercise_cardinality = copy.deepcopy(normalized)
    exercise_cardinality["performance"]["exercises"].pop()
    mutations.append(exercise_cardinality)
    set_cardinality = copy.deepcopy(normalized)
    set_cardinality["performance"]["exercises"][0]["sets"].pop()
    mutations.append(set_cardinality)
    reps = copy.deepcopy(normalized)
    reps["performance"]["exercises"][0]["sets"][0]["reps"] = 5
    mutations.append(reps)
    load_value = copy.deepcopy(normalized)
    load_value["performance"]["exercises"][0]["sets"][0]["load"]["value"] = "80.251"
    mutations.append(load_value)
    load_unit = copy.deepcopy(normalized)
    load_unit["performance"]["exercises"][0]["sets"][0]["load"]["unit"] = "lb"
    mutations.append(load_unit)
    load_basis = copy.deepcopy(normalized)
    load_basis["performance"]["exercises"][0]["sets"][0]["load"]["basis"] = "per_hand"
    mutations.append(load_basis)

    for changed in mutations:
        conflict = await client.post(
            f"/api/v1/schedule/workouts/{plan['id']}/record", json=changed
        )
        assert conflict.status_code == 409, conflict.text
        await assert_saved_unchanged()


@pytest.mark.anyio
@pytest.mark.parametrize(
    "payload",
    [
        {"schema_version": 1, "duration_minutes": 20},
        {
            "schema_version": 1,
            "exercises": [{"name": "Squat", "sets": [{}]}],
        },
        {
            "schema_version": 1,
            "exercises": [],
            "distance": {"value": "2.000", "unit": "mi"},
        },
    ],
    ids=["missing-strength-exercises", "blank-actual-set", "strength-distance"],
)
async def test_planned_performance_must_match_inherited_type(
    client, monkeypatch, payload
) -> None:
    await sign_in(client, monkeypatch)
    season = await create_season(client, name="Validation", starts_on="2026-01-01")
    plan = await create_plan(client, season["id"])

    response = await client.post(
        f"/api/v1/schedule/workouts/{plan['id']}/record",
        json={
            "outcome": "completed",
            "session_id": str(uuid.uuid4()),
            "performed_on": "2026-09-21",
            "performance": payload,
        },
    )

    assert response.status_code == 422
    assert (await client.get("/api/v1/week?starts_on=2026-09-21")).json()["days"][0][
        "planned_workouts"
    ][0]["outcome"] is None


@pytest.mark.anyio
async def test_replacement_performance_uses_actual_type(client, monkeypatch) -> None:
    await sign_in(client, monkeypatch)
    season = await create_season(client, name="Replace", starts_on="2026-01-01")
    plan = await create_plan(client, season["id"])
    base = {
        "outcome": "replaced",
        "session_id": str(uuid.uuid4()),
        "performed_on": "2026-09-21",
        "actual_name": "Ride",
        "actual_activity_type": "ride",
    }

    invalid = await client.post(
        f"/api/v1/schedule/workouts/{plan['id']}/record",
        json={**base, "performance": {"schema_version": 1, "exercises": []}},
    )
    assert invalid.status_code == 422
    valid = await client.post(
        f"/api/v1/schedule/workouts/{plan['id']}/record",
        json={
            **base,
            "performance": {
                "schema_version": 1,
                "distance": {"value": "10.250", "unit": "mi"},
            },
        },
    )
    assert valid.status_code == 200, valid.text
    assert (
        valid.json()["actual_session"]["performance"]["distance"]["value"] == "10.250"
    )


@pytest.mark.anyio
async def test_unplanned_sessions_preserve_rest_multiple_entries_and_historical_season(
    client, monkeypatch
) -> None:
    await sign_in(client, monkeypatch)
    monkeypatch.setattr(
        "koach.services.schedule.utc_now",
        lambda: datetime(2026, 9, 21, 12, tzinfo=UTC),
    )
    current = await create_season(client, name="Current", starts_on="2026-09-01")
    previous = await create_season(
        client,
        name="Previous",
        starts_on="2025-01-01",
        ends_on="2025-12-31",
    )
    assert (
        await client.post(f"/api/v1/seasons/{current['id']}/select-current")
    ).status_code == 200
    rest = await client.post(
        "/api/v1/schedule/rest",
        json={"season_id": current["id"], "planned_on": "2026-09-21"},
    )
    assert rest.status_code == 201
    morning = await client.post(
        "/api/v1/training/sessions",
        json=ride_body(current["id"], uuid.uuid4()),
    )
    evening_id = uuid.uuid4()
    evening = await client.post(
        "/api/v1/training/sessions",
        json={
            "session_id": str(evening_id),
            "season_id": current["id"],
            "performed_on": "2026-09-21",
            "name": "Evening walk",
            "activity_type": "walk",
            "performance": {"schema_version": 1},
            "note": None,
        },
    )
    historical = await client.post(
        "/api/v1/training/sessions",
        json={
            **ride_body(
                previous["id"],
                uuid.uuid4(),
                performed_on="2024-12-31",
                name="Backfilled ride",
                distance="12.750",
            ),
        },
    )
    assert morning.status_code == evening.status_code == historical.status_code == 201

    today = (await client.get("/api/v1/today")).json()
    assert today["day"]["planned_rest"]["id"] == rest.json()["id"]
    assert [session["name"] for session in today["day"]["unplanned_sessions"]] == [
        "Morning ride",
        "Evening walk",
    ]
    assert all(
        session["season_name"] == "Current"
        for session in today["day"]["unplanned_sessions"]
    )
    old = (await client.get("/api/v1/week?starts_on=2024-12-31")).json()
    assert old["days"][0]["unplanned_sessions"][0]["season_id"] == previous["id"]
    assert (
        old["days"][0]["unplanned_sessions"][0]["performance"]["distance"]["value"]
        == "12.750"
    )


@pytest.mark.anyio
async def test_linked_sessions_never_appear_in_unplanned_view(
    client, monkeypatch
) -> None:
    await sign_in(client, monkeypatch)
    season = await create_season(client, name="No duplicates", starts_on="2026-01-01")
    plan = await create_plan(
        client, season["id"], activity_type="ride", name="Planned ride"
    )
    linked = await client.post(
        f"/api/v1/schedule/workouts/{plan['id']}/record",
        json={
            "outcome": "completed",
            "session_id": str(uuid.uuid4()),
            "performed_on": "2026-09-21",
        },
    )
    assert linked.status_code == 200
    unplanned = await client.post(
        "/api/v1/training/sessions",
        json=ride_body(season["id"], uuid.uuid4(), name="Unplanned ride"),
    )
    assert unplanned.status_code == 201

    day = (await client.get("/api/v1/week?starts_on=2026-09-21")).json()["days"][0]
    assert (
        day["planned_workouts"][0]["actual_session"]["id"]
        == linked.json()["actual_session"]["id"]
    )
    assert [session["id"] for session in day["unplanned_sessions"]] == [
        unplanned.json()["id"]
    ]


@pytest.mark.anyio
async def test_unplanned_retry_conflict_privacy_and_global_collision(
    client, monkeypatch
) -> None:
    session_id = uuid.uuid4()
    unauthenticated = await client.post(
        "/api/v1/training/sessions",
        json=ride_body(uuid.uuid4(), session_id),
    )
    assert unauthenticated.status_code == 401
    await sign_in(client, monkeypatch)
    season = await create_season(client, name="Retry", starts_on="2026-01-01")
    body = ride_body(season["id"], session_id)
    first = await client.post("/api/v1/training/sessions", json=body)
    identical = await client.post(
        "/api/v1/training/sessions", json={**body, "name": "  Morning ride "}
    )
    assert first.status_code == identical.status_code == 201
    assert identical.json() == first.json()
    conflict = await client.post(
        "/api/v1/training/sessions", json={**body, "note": "Different"}
    )
    assert conflict.status_code == 409
    assert conflict.json()["detail"] == "session ID is already in use"
    another_season = await create_season(client, name="Another", starts_on="2026-01-01")
    conflicts = [
        {**body, "season_id": another_season["id"]},
        {**body, "performed_on": "2026-09-22"},
        {**body, "name": "Evening ride"},
        {
            **body,
            "activity_type": "walk",
            "performance": {"schema_version": 1},
        },
        {
            **body,
            "performance": {
                "schema_version": 1,
                "duration_minutes": 26,
                "distance": {"value": "6.500", "unit": "km"},
            },
        },
        {
            **body,
            "performance": {
                "schema_version": 1,
                "duration_minutes": 25,
                "distance": {"value": "6.750", "unit": "km"},
            },
        },
        {
            **body,
            "performance": {
                "schema_version": 1,
                "duration_minutes": 25,
                "distance": {"value": "6.500", "unit": "mi"},
            },
        },
    ]
    for changed in conflicts:
        changed_response = await client.post("/api/v1/training/sessions", json=changed)
        assert changed_response.status_code == 409
        assert changed_response.json()["detail"] == "session ID is already in use"
    async with db.async_session() as saved:
        assert (
            await saved.scalar(select(func.count()).select_from(TrainingSession)) == 1
        )
        unchanged = await saved.get(TrainingSession, session_id)
        assert unchanged is not None
        assert unchanged.performance["distance"]["value"] == "6.500"

    linked_id = uuid.uuid4()
    plan = await create_plan(
        client, season["id"], activity_type="ride", name="Linked ride"
    )
    linked = await client.post(
        f"/api/v1/schedule/workouts/{plan['id']}/record",
        json={
            "outcome": "completed",
            "session_id": str(linked_id),
            "performed_on": "2026-09-21",
        },
    )
    assert linked.status_code == 200
    linked_reuse = await client.post(
        "/api/v1/training/sessions", json=ride_body(season["id"], linked_id)
    )
    assert linked_reuse.status_code == 409
    assert linked_reuse.json()["detail"] == "session ID is already in use"

    async with db.async_session() as session:
        owner_id = await session.scalar(select(Account.id))
        assert owner_id is not None
        foreign = Account(
            auth_issuer="foreign", auth_subject="foreign", time_zone="UTC"
        )
        session.add(foreign)
        await session.flush()
        foreign_season = HealthSeason(
            account_id=foreign.id, name="Hidden", starts_on=date(2026, 1, 1)
        )
        session.add(foreign_season)
        await session.flush()
        global_id = uuid.uuid4()
        session.add(
            TrainingSession(
                id=global_id,
                account_id=foreign.id,
                season_id=foreign_season.id,
                planned_workout_id=None,
                performed_on=date(2026, 9, 21),
                name="Hidden",
                activity_type="walk",
                performance={"schema_version": 1},
                note=None,
            )
        )
        await session.commit()

    missing = await client.post(
        "/api/v1/training/sessions", json=ride_body(uuid.uuid4(), uuid.uuid4())
    )
    unowned = await client.post(
        "/api/v1/training/sessions",
        json=ride_body(foreign_season.id, uuid.uuid4()),
    )
    global_collision = await client.post(
        "/api/v1/training/sessions", json=ride_body(season["id"], global_id)
    )
    assert missing.status_code == unowned.status_code == 404
    assert global_collision.status_code == 409
    assert global_collision.json()["detail"] == "session ID is already in use"
    assert "Hidden" not in str(
        (await client.get("/api/v1/week?starts_on=2026-09-21")).json()
    )


async def _blocked_unplanned_calls(client, monkeypatch, account_id, bodies):
    attempts = 0
    all_attempted = asyncio.Event()
    lock_returned = asyncio.Event()
    original_lock = ScheduleRepository.lock_account

    async def observed_lock(self, requested_account_id):
        nonlocal attempts
        attempts += 1
        if attempts == len(bodies):
            all_attempted.set()
        result = await original_lock(self, requested_account_id)
        lock_returned.set()
        return result

    monkeypatch.setattr(ScheduleRepository, "lock_account", observed_lock)
    async with db.async_session() as blocker:
        locked = await blocker.scalar(
            select(Account).where(Account.id == account_id).with_for_update()
        )
        assert locked is not None
        calls = [
            asyncio.create_task(client.post("/api/v1/training/sessions", json=body))
            for body in bodies
        ]
        await asyncio.wait_for(all_attempted.wait(), timeout=1)
        with pytest.raises(TimeoutError):
            await asyncio.wait_for(lock_returned.wait(), timeout=0.1)
        assert all(not call.done() for call in calls)
        await blocker.commit()
        return await asyncio.gather(*calls)


@pytest.mark.anyio
async def test_unplanned_account_lock_serializes_identical_retries(
    client, monkeypatch
) -> None:
    await sign_in(client, monkeypatch)
    season = await create_season(client, name="Race", starts_on="2026-01-01")
    async with db.async_session() as session:
        account_id = await session.scalar(select(Account.id))
        assert account_id is not None
    shared = uuid.uuid4()
    body = ride_body(season["id"], shared)
    responses = await _blocked_unplanned_calls(
        client, monkeypatch, account_id, [body, body]
    )
    assert [response.status_code for response in responses] == [201, 201]
    assert responses[0].json() == responses[1].json()


@pytest.mark.anyio
async def test_unplanned_account_lock_serializes_conflicting_retries(
    client, monkeypatch
) -> None:
    await sign_in(client, monkeypatch)
    season = await create_season(client, name="Race", starts_on="2026-01-01")
    async with db.async_session() as session:
        account_id = await session.scalar(select(Account.id))
        assert account_id is not None
    shared = uuid.uuid4()
    responses = await _blocked_unplanned_calls(
        client,
        monkeypatch,
        account_id,
        [
            ride_body(season["id"], shared, name="First"),
            ride_body(season["id"], shared, name="Second"),
        ],
    )
    assert sorted(response.status_code for response in responses) == [201, 409]


@pytest.mark.anyio
async def test_unplanned_account_lock_serializes_distinct_session_ids(
    client, monkeypatch
) -> None:
    await sign_in(client, monkeypatch)
    season = await create_season(client, name="Race", starts_on="2026-01-01")
    async with db.async_session() as session:
        account_id = await session.scalar(select(Account.id))
        assert account_id is not None
    responses = await _blocked_unplanned_calls(
        client,
        monkeypatch,
        account_id,
        [
            ride_body(season["id"], uuid.uuid4(), name="One"),
            ride_body(season["id"], uuid.uuid4(), name="Two"),
        ],
    )
    assert [response.status_code for response in responses] == [201, 201]
    async with db.async_session() as session:
        assert (
            await session.scalar(select(func.count()).select_from(TrainingSession)) == 2
        )


@pytest.mark.anyio
async def test_unplanned_post_flush_failure_rolls_back(client, monkeypatch) -> None:
    await sign_in(client, monkeypatch)
    season = await create_season(client, name="Rollback", starts_on="2026-01-01")
    async with db.async_session() as setup:
        account = await setup.scalar(select(Account))
        assert account is not None
    original = ScheduleRepository.create_training_session

    async def fail_after_flush(self, *args, **kwargs):
        await original(self, *args, **kwargs)
        raise RuntimeError("synthetic failure after flush")

    monkeypatch.setattr(ScheduleRepository, "create_training_session", fail_after_flush)
    body = UnplannedSessionCreate.model_validate(ride_body(season["id"], uuid.uuid4()))
    with pytest.raises(RuntimeError, match="synthetic failure after flush"):
        async with db.async_session() as session:
            saved_account = await session.get(Account, account.id)
            assert saved_account is not None
            await ScheduleService(session).create_unplanned_session(saved_account, body)

    async with db.async_session() as fresh:
        assert (
            await fresh.scalar(select(func.count()).select_from(TrainingSession)) == 0
        )
