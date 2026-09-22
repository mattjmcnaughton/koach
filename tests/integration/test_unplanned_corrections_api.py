# ruff: noqa: F811 -- imported pytest fixtures are intentionally injected by name.
from __future__ import annotations

import asyncio
import uuid
from datetime import date

import pytest
from sqlalchemy import select

from koach import db
from koach.dtos.schedule import UnplannedSessionUpdate
from koach.models import Account, HealthSeason, TrainingSession
from koach.repositories.schedule import ScheduleRepository
from koach.services.schedule import ScheduleService
from tests.integration.history_corrections_support import record, unplanned_update_body
from tests.integration.test_detailed_recording_api import ride_body
from tests.integration.test_recording_api import create_plan
from tests.integration.test_seasons_api import (  # noqa: F401
    client,
    create_season,
    season_app,
    sign_in,
)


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
