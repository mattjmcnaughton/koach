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
from koach.dtos.schedule import CorrectWorkoutBody, UnplannedSessionUpdate
from koach.models import Account, HealthSeason, PlannedWorkout, TrainingSession
from koach.repositories.schedule import ScheduleRepository
from koach.services.schedule import ScheduleService
from tests.integration.test_detailed_recording_api import ride_body
from tests.integration.test_recording_api import create_plan
from tests.integration.test_seasons_api import (  # noqa: F401
    client,
    create_season,
    season_app,
    sign_in,
)

correction_adapter = TypeAdapter(CorrectWorkoutBody)


async def record(
    client,
    plan: dict[str, object],
    outcome: str,
    *,
    performed_on: str = "2026-09-21",
) -> dict[str, object]:
    body: dict[str, object] = {"outcome": outcome}
    if outcome == "skipped":
        body["reason"] = "Needed recovery."
    else:
        body.update(
            session_id=str(uuid.uuid4()),
            performed_on=performed_on,
            performance=None,
            note=None,
        )
        if outcome == "replaced":
            body.update(actual_name="Easy ride", actual_activity_type="ride")
    response = await client.post(
        f"/api/v1/schedule/workouts/{plan['id']}/record", json=body
    )
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.anyio
async def test_history_lists_sessions_and_skips_once_in_reverse_effective_order(
    client, monkeypatch
) -> None:
    await sign_in(client, monkeypatch)
    previous = await create_season(
        client, name="Previous", starts_on="2025-01-01", ends_on="2025-12-31"
    )
    current = await create_season(client, name="Current", starts_on="2026-01-01")
    completed_plan = await create_plan(client, previous["id"], planned_on="2026-09-20")
    completed = await record(
        client, completed_plan, "completed", performed_on="2026-09-24"
    )
    skipped_plan = await create_plan(
        client,
        current["id"],
        planned_on="2026-09-23",
        name="Recovery run",
        activity_type="run",
    )
    skipped = await record(client, skipped_plan, "skipped")
    untouched = await create_plan(
        client,
        current["id"],
        planned_on="2026-09-25",
        name="Untouched",
        activity_type="walk",
    )
    unplanned_id = uuid.uuid4()
    unplanned_response = await client.post(
        "/api/v1/training/sessions",
        json=ride_body(
            current["id"],
            unplanned_id,
            performed_on="2026-09-22",
            distance="6.500",
        ),
    )
    assert unplanned_response.status_code == 201, unplanned_response.text
    partial_plan = await create_plan(
        client, current["id"], planned_on="2026-09-19", name="Partial strength"
    )
    partial = await record(client, partial_plan, "partial", performed_on="2026-09-21")
    replaced_plan = await create_plan(
        client, current["id"], planned_on="2026-09-18", name="Replaced strength"
    )
    replaced = await record(
        client, replaced_plan, "replaced", performed_on="2026-09-20"
    )

    response = await client.get("/api/v1/history")

    assert response.status_code == 200, response.text
    entries = response.json()["entries"]
    assert [(entry["kind"], entry["effective_on"]) for entry in entries] == [
        ("planned", "2026-09-24"),
        ("planned", "2026-09-23"),
        ("unplanned", "2026-09-22"),
        ("planned", "2026-09-21"),
        ("planned", "2026-09-20"),
    ]
    assert entries[0]["workout"] == completed
    assert entries[1]["workout"] == skipped
    assert entries[2]["session"]["id"] == str(unplanned_id)
    assert entries[2]["session"]["performance"]["distance"]["value"] == "6.500"
    assert entries[3]["workout"] == partial
    assert entries[4]["workout"] == replaced
    assert entries[0]["workout"]["actual_session"]["performance"] == {
        "schema_version": 1,
        "exercises": [],
    }
    assert entries[3]["workout"]["actual_session"]["performance"] == {
        "schema_version": 1,
        "exercises": [],
    }
    assert (
        entries[0]["workout"]["actual_session"]["performance"]
        != entries[0]["workout"]["prescription"]
    )
    serialized = response.text
    actual = completed["actual_session"]
    assert isinstance(actual, dict)
    assert serialized.count(str(actual["id"])) == 1
    assert str(untouched["id"]) not in serialized


@pytest.mark.anyio
async def test_history_season_filter_preserves_snapshot_and_hides_inaccessible_ids(
    client, monkeypatch
) -> None:
    await sign_in(client, monkeypatch)
    previous = await create_season(client, name="Previous", starts_on="2025-01-01")
    current = await create_season(client, name="Current", starts_on="2026-01-01")
    plan = await create_plan(client, previous["id"], planned_on="2025-08-01")
    original = copy.deepcopy(plan["prescription"])
    saved = await record(client, plan, "partial", performed_on="2025-08-03")
    await record(
        client,
        await create_plan(client, current["id"], planned_on="2026-08-01"),
        "completed",
        performed_on="2026-08-01",
    )

    filtered = await client.get(f"/api/v1/history?season_id={previous['id']}")

    assert filtered.status_code == 200, filtered.text
    assert len(filtered.json()["entries"]) == 1
    entry = filtered.json()["entries"][0]
    assert entry["workout"] == saved
    assert entry["workout"]["prescription"] == original
    assert entry["workout"]["planned_on"] == "2025-08-01"
    assert entry["workout"]["actual_session"]["performed_on"] == "2025-08-03"

    inaccessible = await client.get(f"/api/v1/history?season_id={uuid.uuid4()}")
    async with db.async_session() as session:
        foreign = Account(
            auth_issuer="history-foreign",
            auth_subject="history-foreign",
            time_zone="UTC",
        )
        session.add(foreign)
        await session.flush()
        foreign_season = HealthSeason(
            account_id=foreign.id, name="Hidden", starts_on=date(2026, 1, 1)
        )
        session.add(foreign_season)
        await session.flush()
        session.add(
            TrainingSession(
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
    foreign_response = await client.get(
        f"/api/v1/history?season_id={foreign_season.id}"
    )
    assert inaccessible.status_code == foreign_response.status_code == 404
    assert inaccessible.json() == foreign_response.json()
    assert "Hidden" not in (await client.get("/api/v1/history")).text


@pytest.mark.anyio
async def test_history_same_date_cross_kind_order_is_stable_on_repeat(
    client, monkeypatch
) -> None:
    await sign_in(client, monkeypatch)
    season = await create_season(client, name="Tie", starts_on="2026-01-01")
    skipped_plan = await create_plan(
        client, season["id"], planned_on="2026-09-21", name="First-created skip"
    )
    await record(client, skipped_plan, "skipped")
    unplanned = await client.post(
        "/api/v1/training/sessions",
        json=ride_body(
            season["id"], uuid.uuid4(), performed_on="2026-09-21", name="Later ride"
        ),
    )
    assert unplanned.status_code == 201
    linked_plan = await create_plan(
        client, season["id"], planned_on="2026-09-20", name="Latest linked"
    )
    await record(client, linked_plan, "completed", performed_on="2026-09-21")

    first = await client.get("/api/v1/history")
    second = await client.get("/api/v1/history")

    assert first.status_code == second.status_code == 200
    assert first.json() == second.json()
    entries = first.json()["entries"]
    assert [entry["effective_on"] for entry in entries] == ["2026-09-21"] * 3
    assert [
        entry.get("workout", {}).get("name") or entry.get("session", {}).get("name")
        for entry in entries
    ] == ["Latest linked", "Later ride", "First-created skip"]


@pytest.mark.anyio
async def test_history_read_waits_for_account_writer_and_returns_one_committed_matrix(
    client, monkeypatch
) -> None:
    await sign_in(client, monkeypatch)
    season = await create_season(client, name="Coherent", starts_on="2026-01-01")
    plan = await create_plan(client, season["id"])
    recorded = await record(client, plan, "completed", performed_on="2026-09-22")
    actual = recorded["actual_session"]
    assert isinstance(actual, dict)
    read_attempted = asyncio.Event()
    read_returned = asyncio.Event()
    original_read_lock = ScheduleRepository.lock_account_for_read

    async def observed_read_lock(self, account_id):
        read_attempted.set()
        result = await original_read_lock(self, account_id)
        read_returned.set()
        return result

    monkeypatch.setattr(ScheduleRepository, "lock_account_for_read", observed_read_lock)
    async with db.async_session() as writer:
        account = await writer.scalar(select(Account).with_for_update())
        saved_plan = await writer.get(PlannedWorkout, uuid.UUID(str(plan["id"])))
        saved_actual = await writer.get(TrainingSession, uuid.UUID(actual["id"]))
        assert (
            account is not None and saved_plan is not None and saved_actual is not None
        )
        await writer.delete(saved_actual)
        saved_plan.outcome = "skipped"
        saved_plan.outcome_note = "Committed recovery."
        await writer.flush()

        call = asyncio.create_task(client.get("/api/v1/history"))
        await asyncio.wait_for(read_attempted.wait(), timeout=1)
        with pytest.raises(TimeoutError):
            await asyncio.wait_for(read_returned.wait(), timeout=0.15)
        assert not call.done()
        await writer.commit()
        response = await call

    assert response.status_code == 200
    entries = response.json()["entries"]
    assert len(entries) == 1
    assert entries[0]["workout"]["outcome"] == "skipped"
    assert entries[0]["workout"]["outcome_note"] == "Committed recovery."
    assert entries[0]["workout"]["actual_session"] is None


def correction_body(
    outcome: str,
    session_id: uuid.UUID | str | None = None,
    *,
    discard_actual: bool = False,
) -> dict[str, object]:
    if outcome == "unrecorded":
        return {"outcome": outcome, "discard_actual": discard_actual}
    if outcome == "skipped":
        return {
            "outcome": outcome,
            "reason": "  Corrected recovery. ",
            "discard_actual": discard_actual,
        }
    body: dict[str, object] = {
        "outcome": outcome,
        "session_id": str(session_id or uuid.uuid4()),
        "performed_on": "2026-10-28",
        "performance": (
            {
                "schema_version": 1,
                "exercises": [
                    {
                        "name": "Carry",
                        "sets": [
                            {
                                "load": {
                                    "value": "80.250",
                                    "unit": "kg",
                                    "basis": "total",
                                }
                            }
                        ],
                    }
                ],
            }
            if outcome != "replaced"
            else {
                "schema_version": 1,
                "distance": {"value": "9.500", "unit": "km"},
            }
        ),
        "note": "  Corrected note. ",
    }
    if outcome == "replaced":
        body.update(actual_name="Corrected ride", actual_activity_type="ride")
    return body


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
@pytest.mark.parametrize("target", ["skipped", "unrecorded"])
async def test_planned_correction_requires_discard_ack_and_preserves_old_state(
    client, monkeypatch, target
) -> None:
    await sign_in(client, monkeypatch)
    season = await create_season(client, name="Discard", starts_on="2026-01-01")
    plan = await create_plan(client, season["id"])
    before = await record(client, plan, "partial", performed_on="2026-09-23")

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


def unplanned_update_body(
    *,
    name: str = "Evening walk",
    activity_type: str = "walk",
    distance: str = "2.250",
) -> dict[str, object]:
    return {
        "performed_on": "2026-09-25",
        "name": name,
        "activity_type": activity_type,
        "performance": {
            "schema_version": 1,
            "distance": {"value": distance, "unit": "km"},
        },
        "note": "  Corrected unplanned. ",
    }


@pytest.mark.anyio
async def test_unplanned_correction_updates_actual_in_place_and_retains_season(
    client, monkeypatch
) -> None:
    await sign_in(client, monkeypatch)
    season = await create_season(client, name="Unplanned", starts_on="2026-01-01")
    session_id = uuid.uuid4()
    created = await client.post(
        "/api/v1/training/sessions",
        json=ride_body(season["id"], session_id),
    )
    assert created.status_code == 201

    response = await client.patch(
        f"/api/v1/training/sessions/{session_id}", json=unplanned_update_body()
    )

    assert response.status_code == 200, response.text
    assert response.json() == {
        "id": str(session_id),
        "season_id": season["id"],
        "season_name": "Unplanned",
        "performed_on": "2026-09-25",
        "name": "Evening walk",
        "activity_type": "walk",
        "performance": {
            "schema_version": 1,
            "distance": {"value": "2.250", "unit": "km"},
        },
        "note": "Corrected unplanned.",
    }
    history = (await client.get("/api/v1/history")).json()["entries"]
    assert history == [
        {
            "kind": "unplanned",
            "effective_on": "2026-09-25",
            "session": response.json(),
        }
    ]


@pytest.mark.anyio
async def test_canonical_unplanned_correction_retry_is_one_normalized_row(
    client, monkeypatch
) -> None:
    await sign_in(client, monkeypatch)
    season = await create_season(client, name="Retry", starts_on="2026-01-01")
    session_id = uuid.uuid4()
    created = await client.post(
        "/api/v1/training/sessions", json=ride_body(season["id"], session_id)
    )
    assert created.status_code == 201
    padded = {
        "performed_on": "2026-09-25",
        "name": "  Corrected strength  ",
        "activity_type": "strength",
        "performance": None,
        "note": "  Canonical note.  ",
    }
    canonical = {
        "performed_on": "2026-09-25",
        "name": "Corrected strength",
        "activity_type": "strength",
        "note": "Canonical note.",
    }

    first = await client.patch(f"/api/v1/training/sessions/{session_id}", json=padded)
    retry = await client.patch(
        f"/api/v1/training/sessions/{session_id}", json=canonical
    )

    assert first.status_code == retry.status_code == 200
    assert retry.json() == first.json()
    assert retry.json()["id"] == str(session_id)
    assert retry.json()["season_id"] == season["id"]
    assert retry.json()["performance"] == {"schema_version": 1, "exercises": []}
    async with db.async_session() as session:
        rows = list(
            await session.scalars(
                select(TrainingSession).where(TrainingSession.id == session_id)
            )
        )
        assert len(rows) == 1
        assert rows[0].season_id == uuid.UUID(str(season["id"]))
        assert (
            rows[0].performed_on,
            rows[0].name,
            rows[0].activity_type,
            rows[0].performance,
            rows[0].note,
        ) == (
            date(2026, 9, 25),
            "Corrected strength",
            "strength",
            {"schema_version": 1, "exercises": []},
            "Canonical note.",
        )


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("activity_type", "performance", "expected"),
    [
        ("walk", None, {"schema_version": 1}),
        ("strength", None, {"schema_version": 1, "exercises": []}),
    ],
    ids=["cardio-null", "strength-null"],
)
async def test_unplanned_correction_clears_old_detail_to_typed_unknown(
    client, monkeypatch, activity_type, performance, expected
) -> None:
    await sign_in(client, monkeypatch)
    season = await create_season(client, name="Clear", starts_on="2026-01-01")
    session_id = uuid.uuid4()
    assert (
        await client.post(
            "/api/v1/training/sessions", json=ride_body(season["id"], session_id)
        )
    ).status_code == 201

    response = await client.patch(
        f"/api/v1/training/sessions/{session_id}",
        json={
            "performed_on": "2026-09-25",
            "name": "Cleared actual",
            "activity_type": activity_type,
            "performance": performance,
            "note": None,
        },
    )

    assert response.status_code == 200, response.text
    assert response.json()["performance"] == expected
    assert "distance" not in response.json()["performance"]
    async with db.async_session() as session:
        saved = await session.get(TrainingSession, session_id)
        assert saved is not None and saved.performance == expected


@pytest.mark.anyio
async def test_unplanned_correction_validates_new_type_and_preserves_old_row(
    client, monkeypatch
) -> None:
    await sign_in(client, monkeypatch)
    season = await create_season(client, name="Invalid", starts_on="2026-01-01")
    session_id = uuid.uuid4()
    created = await client.post(
        "/api/v1/training/sessions", json=ride_body(season["id"], session_id)
    )
    assert created.status_code == 201
    invalid = unplanned_update_body(activity_type="strength")

    response = await client.patch(
        f"/api/v1/training/sessions/{session_id}", json=invalid
    )

    assert response.status_code == 422
    assert (await client.get("/api/v1/history")).json()["entries"][0][
        "session"
    ] == created.json()


@pytest.mark.anyio
async def test_unplanned_correction_is_private_and_hides_linked_or_foreign_ids(
    client, monkeypatch
) -> None:
    missing_id = uuid.uuid4()
    body = unplanned_update_body()
    assert (
        await client.patch(f"/api/v1/training/sessions/{missing_id}", json=body)
    ).status_code == 401
    await sign_in(client, monkeypatch)
    season = await create_season(client, name="Scope", starts_on="2026-01-01")
    plan = await create_plan(client, season["id"])
    linked = await record(client, plan, "completed")
    linked_actual = linked["actual_session"]
    assert isinstance(linked_actual, dict)
    linked_id = linked_actual["id"]

    async with db.async_session() as session:
        foreign = Account(
            auth_issuer="unplanned-foreign",
            auth_subject="unplanned-foreign",
            time_zone="UTC",
        )
        session.add(foreign)
        await session.flush()
        foreign_season = HealthSeason(
            account_id=foreign.id, name="Hidden", starts_on=date(2026, 1, 1)
        )
        session.add(foreign_season)
        await session.flush()
        foreign_session = TrainingSession(
            account_id=foreign.id,
            season_id=foreign_season.id,
            planned_workout_id=None,
            performed_on=date(2026, 9, 21),
            name="Hidden",
            activity_type="walk",
            performance={"schema_version": 1},
            note=None,
        )
        session.add(foreign_session)
        await session.commit()

    responses = [
        await client.patch(f"/api/v1/training/sessions/{identifier}", json=body)
        for identifier in (missing_id, linked_id, foreign_session.id)
    ]
    assert [response.status_code for response in responses] == [404, 404, 404]
    assert responses[0].json() == responses[1].json() == responses[2].json()
    async with db.async_session() as session:
        unchanged = await session.get(TrainingSession, foreign_session.id)
        assert unchanged is not None and unchanged.name == "Hidden"


@pytest.mark.anyio
async def test_unplanned_correction_late_failure_rolls_back_exact_old_tuple(
    client, monkeypatch
) -> None:
    await sign_in(client, monkeypatch)
    season = await create_season(client, name="Rollback", starts_on="2026-01-01")
    session_id = uuid.uuid4()
    created = await client.post(
        "/api/v1/training/sessions", json=ride_body(season["id"], session_id)
    )
    assert created.status_code == 201
    original_update = ScheduleRepository.update_training_session

    async def fail_after_flush(self, *args, **kwargs):
        await original_update(self, *args, **kwargs)
        raise RuntimeError("synthetic unplanned failure after flush")

    monkeypatch.setattr(ScheduleRepository, "update_training_session", fail_after_flush)
    body = UnplannedSessionUpdate.model_validate(unplanned_update_body())
    async with db.async_session() as setup:
        account_id = await setup.scalar(select(Account.id))
        assert account_id is not None
    with pytest.raises(RuntimeError, match="synthetic unplanned failure"):
        async with db.async_session() as session:
            account = await session.get(Account, account_id)
            assert account is not None
            await ScheduleService(session).correct_unplanned_session(
                account, session_id, body
            )
    async with db.async_session() as session:
        unchanged = await session.get(TrainingSession, session_id)
        assert unchanged is not None
        assert {
            "id": str(unchanged.id),
            "season_id": str(unchanged.season_id),
            "performed_on": unchanged.performed_on.isoformat(),
            "name": unchanged.name,
            "activity_type": unchanged.activity_type,
            "performance": unchanged.performance,
            "note": unchanged.note,
        } == {
            key: created.json()[key]
            for key in (
                "id",
                "season_id",
                "performed_on",
                "name",
                "activity_type",
                "performance",
                "note",
            )
        }


@pytest.mark.anyio
async def test_unplanned_correction_observably_locks_account_before_session(
    client, monkeypatch
) -> None:
    await sign_in(client, monkeypatch)
    season = await create_season(client, name="Lock", starts_on="2026-01-01")
    session_id = uuid.uuid4()
    assert (
        await client.post(
            "/api/v1/training/sessions", json=ride_body(season["id"], session_id)
        )
    ).status_code == 201
    async with db.async_session() as session:
        account_id = await session.scalar(select(Account.id))
        assert account_id is not None
    account_attempted = asyncio.Event()
    session_attempted = asyncio.Event()
    original_account_lock = ScheduleRepository.lock_account
    original_session_lock = ScheduleRepository.get_unplanned_session_for_update

    async def observed_account(self, requested_account_id):
        account_attempted.set()
        return await original_account_lock(self, requested_account_id)

    async def observed_session(self, requested_account_id, requested_session_id):
        session_attempted.set()
        return await original_session_lock(
            self, requested_account_id, requested_session_id
        )

    monkeypatch.setattr(ScheduleRepository, "lock_account", observed_account)
    monkeypatch.setattr(
        ScheduleRepository, "get_unplanned_session_for_update", observed_session
    )
    async with db.async_session() as blocker:
        locked = await blocker.scalar(
            select(Account).where(Account.id == account_id).with_for_update()
        )
        assert locked is not None
        call = asyncio.create_task(
            client.patch(
                f"/api/v1/training/sessions/{session_id}",
                json=unplanned_update_body(),
            )
        )
        await asyncio.wait_for(account_attempted.wait(), timeout=1)
        with pytest.raises(TimeoutError):
            await asyncio.wait_for(session_attempted.wait(), timeout=0.15)
        await blocker.commit()
        response = await call
    assert response.status_code == 200
    assert session_attempted.is_set()


@pytest.mark.anyio
async def test_concurrent_unplanned_corrections_retain_one_id_and_season(
    client, monkeypatch
) -> None:
    await sign_in(client, monkeypatch)
    season = await create_season(client, name="Race", starts_on="2026-01-01")
    session_id = uuid.uuid4()
    assert (
        await client.post(
            "/api/v1/training/sessions", json=ride_body(season["id"], session_id)
        )
    ).status_code == 201
    first = unplanned_update_body(name="First", distance="1.250")
    second = unplanned_update_body(name="Second", distance="2.750")
    responses = await asyncio.gather(
        client.patch(f"/api/v1/training/sessions/{session_id}", json=first),
        client.patch(f"/api/v1/training/sessions/{session_id}", json=second),
    )
    assert [response.status_code for response in responses] == [200, 200]
    async with db.async_session() as session:
        rows = list(
            await session.scalars(
                select(TrainingSession).where(TrainingSession.id == session_id)
            )
        )
        assert len(rows) == 1
        assert rows[0].season_id == uuid.UUID(str(season["id"]))
        expected = first if rows[0].name == "First" else second
        assert rows[0].name in {"First", "Second"}
        assert rows[0].performance == expected["performance"]
