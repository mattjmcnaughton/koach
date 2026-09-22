# ruff: noqa: F811 -- imported pytest fixtures are intentionally injected by name.
from __future__ import annotations

import asyncio
import copy
import uuid
from datetime import date
from itertools import product

import pytest
from pydantic import TypeAdapter
from sqlalchemy import func, select

from koach import db
from koach.dtos.schedule import CorrectWorkoutBody
from koach.models import Account, HealthSeason, PlannedWorkout, TrainingSession
from koach.repositories.schedule import ScheduleRepository
from koach.services.schedule import ScheduleService
from tests.integration.history_corrections_support import correction_body, record
from tests.integration.test_detailed_recording_api import ride_body
from tests.integration.test_recording_api import create_plan
from tests.integration.test_seasons_api import (  # noqa: F401
    client,
    create_season,
    season_app,
    sign_in,
)

correction_adapter = TypeAdapter(CorrectWorkoutBody)

TRANSITION_STATES = ["unrecorded", "skipped", "completed", "partial", "replaced"]


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("source", "target"),
    list(product(TRANSITION_STATES, repeat=2)),
    ids=[
        f"{source}-to-{target}"
        for source, target in product(TRANSITION_STATES, repeat=2)
    ],
)
async def test_planned_correction_transition_matrix_and_stable_ids(
    client, monkeypatch, source, target
) -> None:
    await sign_in(client, monkeypatch)
    season = await create_season(client, name="Matrix", starts_on="2026-01-01")
    plan = await create_plan(client, season["id"], name="Strength matrix")
    original = {
        key: copy.deepcopy(plan[key])
        for key in (
            "id",
            "season_id",
            "template_id",
            "planned_on",
            "name",
            "activity_type",
            "prescription",
        )
    }
    current = plan if source == "unrecorded" else await record(client, plan, source)
    existing = current["actual_session"]
    existing_id = existing["id"] if isinstance(existing, dict) else None
    proposed_id = existing_id or str(uuid.uuid4())
    response = await client.patch(
        f"/api/v1/schedule/workouts/{plan['id']}/record",
        json=correction_body(
            target,
            proposed_id,
            discard_actual=existing_id is not None,
        ),
    )

    assert response.status_code == 200, response.text
    corrected = response.json()
    assert {key: corrected[key] for key in original} == original
    if target == "unrecorded":
        assert corrected["outcome"] is None
        assert corrected["outcome_note"] is None
        assert corrected["actual_session"] is None
    elif target == "skipped":
        assert corrected["outcome"] == "skipped"
        assert corrected["outcome_note"] == "Corrected recovery."
        assert corrected["actual_session"] is None
    else:
        assert corrected["outcome"] == target
        assert corrected["outcome_note"] is None
        actual = corrected["actual_session"]
        assert actual["id"] == proposed_id
        assert actual["performed_on"] == "2026-10-28"
        assert actual["note"] == "Corrected note."
        assert (
            actual["performance"] == correction_body(target, proposed_id)["performance"]
        )
        if target == "replaced":
            assert (actual["name"], actual["activity_type"]) == (
                "Corrected ride",
                "ride",
            )
        else:
            assert (actual["name"], actual["activity_type"]) == (
                plan["name"],
                "strength",
            )

    async with db.async_session() as session:
        saved_plan = await session.get(PlannedWorkout, uuid.UUID(str(plan["id"])))
        assert saved_plan is not None
        assert (
            saved_plan.id,
            saved_plan.season_id,
            saved_plan.template_id,
            saved_plan.planned_on,
            saved_plan.name,
            saved_plan.activity_type,
            saved_plan.prescription,
        ) == (
            uuid.UUID(str(original["id"])),
            uuid.UUID(str(original["season_id"])),
            None,
            date.fromisoformat(str(original["planned_on"])),
            original["name"],
            original["activity_type"],
            original["prescription"],
        )
        sessions = list(
            await session.scalars(
                select(TrainingSession).where(
                    TrainingSession.planned_workout_id == saved_plan.id
                )
            )
        )
        target_has_session = target in {"completed", "partial", "replaced"}
        assert len(sessions) == int(target_has_session)
        assert await session.scalar(
            select(func.count()).select_from(TrainingSession)
        ) == int(target_has_session)
        if target_has_session:
            assert str(sessions[0].id) == proposed_id
            if existing_id is not None:
                assert str(sessions[0].id) == existing_id


@pytest.mark.anyio
@pytest.mark.parametrize("source", ["completed", "partial", "replaced"])
@pytest.mark.parametrize("detail", ["quick", "detailed"])
@pytest.mark.parametrize("target", ["skipped", "unrecorded"])
async def test_planned_correction_requires_discard_ack_and_preserves_old_state(
    client, monkeypatch, source, detail, target
) -> None:
    await sign_in(client, monkeypatch)
    season = await create_season(client, name="Discard", starts_on="2026-01-01")
    plan = await create_plan(client, season["id"])
    record_body: dict[str, object] = {
        "outcome": source,
        "session_id": str(uuid.uuid4()),
        "performed_on": "2026-09-23",
        "performance": (
            None
            if detail == "quick"
            else {
                "schema_version": 1,
                "exercises": [
                    {
                        "name": "Carry",
                        "sets": [
                            {
                                "reps": 8,
                                "load": {
                                    "value": "70.500",
                                    "unit": "kg",
                                    "basis": "total",
                                },
                            }
                        ],
                    }
                ],
            }
        ),
        "note": "Exact old note.",
    }
    if source == "replaced":
        record_body.update(
            actual_name="Replacement strength", actual_activity_type="strength"
        )
    recorded = await client.post(
        f"/api/v1/schedule/workouts/{plan['id']}/record", json=record_body
    )
    assert recorded.status_code == 200, recorded.text
    before = recorded.json()

    rejected = await client.patch(
        f"/api/v1/schedule/workouts/{plan['id']}/record",
        json=correction_body(target),
    )

    assert rejected.status_code == 409
    persisted = await client.get("/api/v1/history")
    assert persisted.status_code == 200
    assert persisted.json()["entries"] == [
        {
            "kind": "planned",
            "effective_on": "2026-09-23",
            "workout": before,
        }
    ]


@pytest.mark.anyio
async def test_planned_session_correction_rejects_replacing_existing_identity(
    client, monkeypatch
) -> None:
    await sign_in(client, monkeypatch)
    season = await create_season(client, name="Identity", starts_on="2026-01-01")
    plan = await create_plan(client, season["id"])
    before = await record(client, plan, "completed")

    rejected = await client.patch(
        f"/api/v1/schedule/workouts/{plan['id']}/record",
        json=correction_body("partial", uuid.uuid4()),
    )

    assert rejected.status_code == 409
    history = (await client.get("/api/v1/history")).json()["entries"]
    assert history[0]["workout"] == before


@pytest.mark.anyio
async def test_canonical_planned_correction_retry_returns_one_equal_record(
    client, monkeypatch
) -> None:
    await sign_in(client, monkeypatch)
    season = await create_season(client, name="Retry", starts_on="2026-01-01")
    plan = await create_plan(client, season["id"])
    session_id = uuid.uuid4()
    padded = correction_body("completed", session_id)
    padded["note"] = "  Corrected note.  "
    performance = padded["performance"]
    assert isinstance(performance, dict)
    exercises = performance["exercises"]
    assert isinstance(exercises, list)
    exercises[0]["name"] = "  Carry  "
    canonical = correction_body("completed", session_id)

    first = await client.patch(
        f"/api/v1/schedule/workouts/{plan['id']}/record", json=padded
    )
    retry = await client.patch(
        f"/api/v1/schedule/workouts/{plan['id']}/record", json=canonical
    )

    assert first.status_code == retry.status_code == 200
    assert retry.json() == first.json()
    async with db.async_session() as session:
        rows = list(
            await session.scalars(
                select(TrainingSession).where(
                    TrainingSession.planned_workout_id == uuid.UUID(str(plan["id"]))
                )
            )
        )
        assert len(rows) == 1 and rows[0].id == session_id
        assert rows[0].note == "Corrected note."
        assert rows[0].performance == canonical["performance"]


@pytest.mark.anyio
async def test_incompatible_planned_correction_performance_leaves_exact_old_state(
    client, monkeypatch
) -> None:
    await sign_in(client, monkeypatch)
    season = await create_season(client, name="Invalid result", starts_on="2026-01-01")
    plan = await create_plan(client, season["id"])
    before = await record(client, plan, "partial", performed_on="2026-09-23")
    actual = before["actual_session"]
    assert isinstance(actual, dict)

    response = await client.patch(
        f"/api/v1/schedule/workouts/{plan['id']}/record",
        json={
            "outcome": "completed",
            "session_id": actual["id"],
            "performed_on": "2026-09-24",
            "performance": {
                "schema_version": 1,
                "distance": {"value": "5.000", "unit": "km"},
            },
            "note": "Must not save",
        },
    )

    assert response.status_code == 422
    async with db.async_session() as session:
        saved_plan = await session.get(PlannedWorkout, uuid.UUID(str(plan["id"])))
        saved_actual = await session.get(TrainingSession, uuid.UUID(actual["id"]))
        assert saved_plan is not None and saved_actual is not None
        assert saved_plan.outcome == "partial"
        assert {
            "id": str(saved_actual.id),
            "performed_on": saved_actual.performed_on.isoformat(),
            "name": saved_actual.name,
            "activity_type": saved_actual.activity_type,
            "performance": saved_actual.performance,
            "note": saved_actual.note,
        } == actual


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("outcome", "include_null"),
    [
        ("completed", False),
        ("completed", True),
        ("partial", False),
        ("partial", True),
    ],
    ids=["completed-omitted", "completed-null", "partial-omitted", "partial-null"],
)
async def test_no_session_correction_creates_canonical_unknown_without_target_copy(
    client, monkeypatch, outcome, include_null
) -> None:
    await sign_in(client, monkeypatch)
    season = await create_season(client, name="Unknown", starts_on="2026-01-01")
    plan = await create_plan(client, season["id"])
    session_id = uuid.uuid4()
    body: dict[str, object] = {
        "outcome": outcome,
        "session_id": str(session_id),
        "performed_on": "2026-09-23",
    }
    if include_null:
        body["performance"] = None

    response = await client.patch(
        f"/api/v1/schedule/workouts/{plan['id']}/record", json=body
    )

    assert response.status_code == 200, response.text
    actual = response.json()["actual_session"]
    assert actual["performance"] == {"schema_version": 1, "exercises": []}
    assert actual["performance"] != plan["prescription"]
    async with db.async_session() as session:
        rows = list(
            await session.scalars(
                select(TrainingSession).where(
                    TrainingSession.planned_workout_id == uuid.UUID(str(plan["id"]))
                )
            )
        )
        assert len(rows) == 1 and rows[0].id == session_id
        assert rows[0].performance == {"schema_version": 1, "exercises": []}


@pytest.mark.anyio
async def test_planned_correction_uuid_collisions_are_generic_and_leave_plan_unchanged(
    client, monkeypatch
) -> None:
    await sign_in(client, monkeypatch)
    season = await create_season(client, name="Collision", starts_on="2026-01-01")
    plan = await create_plan(client, season["id"])
    owner_collision = uuid.uuid4()
    created = await client.post(
        "/api/v1/training/sessions",
        json=ride_body(season["id"], owner_collision),
    )
    assert created.status_code == 201

    async with db.async_session() as session:
        foreign = Account(
            auth_issuer="w9-foreign", auth_subject="w9-foreign", time_zone="UTC"
        )
        session.add(foreign)
        await session.flush()
        foreign_season = HealthSeason(
            account_id=foreign.id, name="Hidden", starts_on=date(2026, 1, 1)
        )
        session.add(foreign_season)
        await session.flush()
        global_collision = uuid.uuid4()
        session.add(
            TrainingSession(
                id=global_collision,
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

    for collision in (owner_collision, global_collision):
        response = await client.patch(
            f"/api/v1/schedule/workouts/{plan['id']}/record",
            json=correction_body("completed", collision),
        )
        assert response.status_code == 409
        assert response.json()["detail"] == "session ID is already in use"

    week = (await client.get("/api/v1/week?starts_on=2026-09-21")).json()
    unchanged = week["days"][0]["planned_workouts"][0]
    assert unchanged["outcome"] is None and unchanged["actual_session"] is None
    async with db.async_session() as session:
        assert (
            await session.scalar(
                select(func.count())
                .select_from(TrainingSession)
                .where(TrainingSession.account_id != foreign.id)
            )
            == 1
        )


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("source", "target"),
    [
        ("unrecorded", "completed"),
        ("partial", "completed"),
        ("completed", "skipped"),
    ],
    ids=["create", "update", "delete"],
)
async def test_planned_correction_late_failure_rolls_back_whole_matrix(
    client, monkeypatch, source, target
) -> None:
    await sign_in(client, monkeypatch)
    season = await create_season(client, name="Rollback", starts_on="2026-01-01")
    plan = await create_plan(client, season["id"])
    before = plan if source == "unrecorded" else await record(client, plan, source)
    before_actual = copy.deepcopy(before["actual_session"])
    original_record = ScheduleRepository.record_outcome

    async def fail_after_flush(self, *args, **kwargs):
        await original_record(self, *args, **kwargs)
        raise RuntimeError("synthetic correction failure after flush")

    monkeypatch.setattr(ScheduleRepository, "record_outcome", fail_after_flush)
    existing_id = before_actual["id"] if isinstance(before_actual, dict) else None
    body = correction_adapter.validate_python(
        correction_body(
            target,
            existing_id or uuid.uuid4(),
            discard_actual=isinstance(before_actual, dict),
        )
    )
    async with db.async_session() as setup:
        account_id = await setup.scalar(select(Account.id))
        assert account_id is not None

    with pytest.raises(RuntimeError, match="synthetic correction failure"):
        async with db.async_session() as session:
            account = await session.get(Account, account_id)
            assert account is not None
            await ScheduleService(session).correct_workout(
                account, uuid.UUID(str(plan["id"])), body
            )

    async with db.async_session() as fresh:
        saved_plan = await fresh.get(PlannedWorkout, uuid.UUID(str(plan["id"])))
        assert saved_plan is not None
        assert saved_plan.outcome == (None if source == "unrecorded" else source)
        saved_actual = await fresh.scalar(
            select(TrainingSession).where(
                TrainingSession.planned_workout_id == saved_plan.id
            )
        )
        if before_actual is None:
            assert saved_actual is None
        else:
            assert saved_actual is not None
            assert {
                "id": str(saved_actual.id),
                "performed_on": saved_actual.performed_on.isoformat(),
                "name": saved_actual.name,
                "activity_type": saved_actual.activity_type,
                "performance": saved_actual.performance,
                "note": saved_actual.note,
            } == before_actual


@pytest.mark.anyio
async def test_planned_correction_observably_locks_account_before_plan(
    client, monkeypatch
) -> None:
    await sign_in(client, monkeypatch)
    season = await create_season(client, name="Lock order", starts_on="2026-01-01")
    plan = await create_plan(client, season["id"])
    async with db.async_session() as session:
        account_id = await session.scalar(select(Account.id))
        assert account_id is not None

    account_attempted = asyncio.Event()
    plan_attempted = asyncio.Event()
    original_account_lock = ScheduleRepository.lock_account
    original_plan_lock = ScheduleRepository.get_workout_for_update

    async def observed_account_lock(self, requested_account_id):
        account_attempted.set()
        return await original_account_lock(self, requested_account_id)

    async def observed_plan_lock(self, requested_account_id, requested_plan_id):
        plan_attempted.set()
        return await original_plan_lock(self, requested_account_id, requested_plan_id)

    monkeypatch.setattr(ScheduleRepository, "lock_account", observed_account_lock)
    monkeypatch.setattr(
        ScheduleRepository, "get_workout_for_update", observed_plan_lock
    )
    async with db.async_session() as blocker:
        locked = await blocker.scalar(
            select(Account).where(Account.id == account_id).with_for_update()
        )
        assert locked is not None
        call = asyncio.create_task(
            client.patch(
                f"/api/v1/schedule/workouts/{plan['id']}/record",
                json=correction_body("skipped"),
            )
        )
        await asyncio.wait_for(account_attempted.wait(), timeout=1)
        with pytest.raises(TimeoutError):
            await asyncio.wait_for(plan_attempted.wait(), timeout=0.15)
        assert not call.done()
        await blocker.commit()
        response = await call

    assert response.status_code == 200
    assert plan_attempted.is_set()


@pytest.mark.anyio
async def test_concurrent_planned_corrections_leave_one_legal_session(
    client, monkeypatch
) -> None:
    await sign_in(client, monkeypatch)
    season = await create_season(client, name="Race", starts_on="2026-01-01")
    plan = await create_plan(client, season["id"])
    recorded = await record(client, plan, "completed")
    actual = recorded["actual_session"]
    assert isinstance(actual, dict)
    session_id = actual["id"]
    partial_body = correction_body("partial", session_id)
    replaced_body = correction_body("replaced", session_id)

    responses = await asyncio.gather(
        client.patch(
            f"/api/v1/schedule/workouts/{plan['id']}/record", json=partial_body
        ),
        client.patch(
            f"/api/v1/schedule/workouts/{plan['id']}/record", json=replaced_body
        ),
    )

    assert [response.status_code for response in responses] == [200, 200]
    async with db.async_session() as session:
        saved_plan = await session.get(PlannedWorkout, uuid.UUID(str(plan["id"])))
        sessions = list(
            await session.scalars(
                select(TrainingSession).where(
                    TrainingSession.planned_workout_id == uuid.UUID(str(plan["id"]))
                )
            )
        )
        assert saved_plan is not None and saved_plan.outcome in {"partial", "replaced"}
        assert len(sessions) == 1 and str(sessions[0].id) == session_id
        expected = partial_body if saved_plan.outcome == "partial" else replaced_body
        assert sessions[0].performed_on.isoformat() == expected["performed_on"]
        assert sessions[0].performance == expected["performance"]
        assert sessions[0].note == "Corrected note."


@pytest.mark.anyio
async def test_planned_correction_is_private_and_owner_scoped(
    client, monkeypatch
) -> None:
    inaccessible = uuid.uuid4()
    body = correction_body("skipped")
    unauthenticated = await client.patch(
        f"/api/v1/schedule/workouts/{inaccessible}/record", json=body
    )
    assert unauthenticated.status_code == 401
    await sign_in(client, monkeypatch)

    async with db.async_session() as session:
        foreign = Account(
            auth_issuer="w9-scope", auth_subject="w9-scope", time_zone="UTC"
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
            name="Hidden",
            activity_type="walk",
            prescription={"schema_version": 1},
        )
        session.add(foreign_plan)
        await session.commit()

    missing = await client.patch(
        f"/api/v1/schedule/workouts/{inaccessible}/record", json=body
    )
    foreign = await client.patch(
        f"/api/v1/schedule/workouts/{foreign_plan.id}/record", json=body
    )
    assert missing.status_code == foreign.status_code == 404
    assert missing.json() == foreign.json()
    async with db.async_session() as session:
        unchanged = await session.get(PlannedWorkout, foreign_plan.id)
        assert unchanged is not None and unchanged.outcome is None
