# ruff: noqa: F811 -- imported pytest fixtures are intentionally injected by name.
from __future__ import annotations

import asyncio
import copy
import uuid
from datetime import date

import pytest
from sqlalchemy import select

from koach import db
from koach.dtos.schedule import PlannedHistoryEntry, RecordCompleted
from koach.dtos.seasons import SeasonWrite
from koach.models import Account, HealthSeason, PlannedWorkout, TrainingSession
from koach.repositories.schedule import ScheduleRepository
from koach.repositories.seasons import SeasonRepository
from koach.services.schedule import ScheduleService
from koach.services.seasons import SeasonService
from tests.integration.history_corrections_support import record
from tests.integration.test_detailed_recording_api import ride_body
from tests.integration.test_recording_api import create_plan
from tests.integration.test_seasons_api import (  # noqa: F401
    client,
    create_season,
    season_app,
    sign_in,
)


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


@pytest.mark.anyio
async def test_history_blocks_season_rename_and_never_returns_mixed_names(
    client, monkeypatch
) -> None:
    await sign_in(client, monkeypatch)
    season = await create_season(client, name="Old season", starts_on="2026-01-01")
    completed_plan = await create_plan(client, season["id"], name="Completed")
    skipped_plan = await create_plan(client, season["id"], name="Skipped")
    await record(client, completed_plan, "completed")
    await record(client, skipped_plan, "skipped")

    sessions_read = asyncio.Event()
    release_read = asyncio.Event()
    rename_lock_attempted = asyncio.Event()
    original_history_sessions = ScheduleRepository.list_history_sessions
    original_season_lock = SeasonRepository.lock_account

    async def paused_history_sessions(self, account_id, season_id=None):
        rows = await original_history_sessions(self, account_id, season_id)
        sessions_read.set()
        await release_read.wait()
        return rows

    async def observed_season_lock(self, account_id):
        rename_lock_attempted.set()
        return await original_season_lock(self, account_id)

    monkeypatch.setattr(
        ScheduleRepository, "list_history_sessions", paused_history_sessions
    )
    monkeypatch.setattr(SeasonRepository, "lock_account", observed_season_lock)

    async with (
        db.async_session() as reader_session,
        db.async_session() as writer_session,
    ):
        reader_account = await reader_session.scalar(select(Account))
        writer_account = await writer_session.scalar(select(Account))
        assert reader_account is not None and writer_account is not None
        read = asyncio.create_task(
            ScheduleService(reader_session).history(reader_account)
        )
        await asyncio.wait_for(sessions_read.wait(), timeout=1)
        rename = asyncio.create_task(
            SeasonService(writer_session).update(
                writer_account,
                uuid.UUID(str(season["id"])),
                SeasonWrite(name="New season", starts_on="2026-01-01", ends_on=None),
            )
        )
        await asyncio.wait_for(rename_lock_attempted.wait(), timeout=1)
        await asyncio.sleep(0.05)
        assert not rename.done()

        release_read.set()
        old_history = await read
        old_plans = [
            entry
            for entry in old_history.entries
            if isinstance(entry, PlannedHistoryEntry)
        ]
        assert len(old_plans) == len(old_history.entries)
        assert {entry.workout.season_name for entry in old_plans} == {"Old season"}
        await reader_session.commit()
        await rename

    async with db.async_session() as fresh_session:
        account = await fresh_session.scalar(select(Account))
        assert account is not None
        new_history = await ScheduleService(fresh_session).history(account)
        new_plans = [
            entry
            for entry in new_history.entries
            if isinstance(entry, PlannedHistoryEntry)
        ]
        assert len(new_plans) == len(new_history.entries)
        assert {entry.workout.season_name for entry in new_plans} == {"New season"}


@pytest.mark.anyio
async def test_history_blocks_first_save_before_plan_lock_and_returns_old_or_new(
    client, monkeypatch
) -> None:
    await sign_in(client, monkeypatch)
    season = await create_season(client, name="First save", starts_on="2026-01-01")
    plan = await create_plan(client, season["id"], name="Pending")

    sessions_read = asyncio.Event()
    release_read = asyncio.Event()
    writer_lock_attempted = asyncio.Event()
    plan_lock_attempted = asyncio.Event()
    original_history_sessions = ScheduleRepository.list_history_sessions
    original_account_lock = ScheduleRepository.lock_account
    original_plan_lock = ScheduleRepository.get_workout_for_update

    async def paused_history_sessions(self, account_id, season_id=None):
        rows = await original_history_sessions(self, account_id, season_id)
        sessions_read.set()
        await release_read.wait()
        return rows

    async def observed_account_lock(self, account_id):
        writer_lock_attempted.set()
        return await original_account_lock(self, account_id)

    async def observed_plan_lock(self, account_id, plan_id):
        plan_lock_attempted.set()
        return await original_plan_lock(self, account_id, plan_id)

    monkeypatch.setattr(
        ScheduleRepository, "list_history_sessions", paused_history_sessions
    )
    monkeypatch.setattr(ScheduleRepository, "lock_account", observed_account_lock)
    monkeypatch.setattr(
        ScheduleRepository, "get_workout_for_update", observed_plan_lock
    )

    async with (
        db.async_session() as reader_session,
        db.async_session() as writer_session,
    ):
        reader_account = await reader_session.scalar(select(Account))
        writer_account = await writer_session.scalar(select(Account))
        assert reader_account is not None and writer_account is not None
        read = asyncio.create_task(
            ScheduleService(reader_session).history(reader_account)
        )
        await asyncio.wait_for(sessions_read.wait(), timeout=1)
        save = asyncio.create_task(
            ScheduleService(writer_session).record_workout(
                writer_account,
                uuid.UUID(str(plan["id"])),
                RecordCompleted(
                    outcome="completed",
                    session_id=uuid.uuid4(),
                    performed_on="2026-09-22",
                    performance=None,
                    note=None,
                ),
            )
        )
        await asyncio.wait_for(writer_lock_attempted.wait(), timeout=1)
        await asyncio.sleep(0.05)
        assert not save.done()
        assert not plan_lock_attempted.is_set()

        release_read.set()
        old_history = await read
        assert old_history.entries == []
        await reader_session.commit()
        await save
        assert plan_lock_attempted.is_set()

    async with db.async_session() as fresh_session:
        account = await fresh_session.scalar(select(Account))
        assert account is not None
        new_history = await ScheduleService(fresh_session).history(account)
        assert len(new_history.entries) == 1
        new_entry = new_history.entries[0]
        assert isinstance(new_entry, PlannedHistoryEntry)
        assert new_entry.workout.outcome == "completed"
