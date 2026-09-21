# ruff: noqa: F811 -- imported pytest fixtures are intentionally injected by name.
from __future__ import annotations

import asyncio
import json
import uuid
from datetime import UTC, date, datetime

import pytest
from sqlalchemy import func, select, text

from koach import db
from koach.dtos.schedule import ScheduleWorkoutCreate
from koach.models import (
    Account,
    HealthSeason,
    PlannedRestDay,
    PlannedWorkout,
    TrainingSession,
    WorkoutTemplate,
)
from koach.repositories.schedule import ScheduleRepository
from koach.services.schedule import ScheduleService
from tests.integration.test_seasons_api import (  # noqa: F401
    client,
    create_season,
    season_app,
    sign_in,
)
from tests.integration.test_templates_api import strength


async def select_current(client, season_id: str) -> None:
    response = await client.post(f"/api/v1/seasons/{season_id}/select-current")
    assert response.status_code == 200, response.text


@pytest.mark.anyio
async def test_season_and_template_ownership_predicates_fail_independently(
    client, monkeypatch
) -> None:
    await sign_in(client, monkeypatch)
    assert (
        await client.get("/api/v1/week?starts_on=2026-10-01&future=no")
    ).status_code == 422
    assert (
        await client.get("/api/v1/week?starts_on=2026-10-01T00:00:00Z")
    ).status_code == 422
    assert (await client.get("/api/v1/week?starts_on=9999-12-25")).status_code == 200
    assert (await client.get("/api/v1/week?starts_on=9999-12-26")).status_code == 422
    owner_season = await create_season(client, name="Owner", starts_on="2026-01-01")
    owner_template = (await client.post("/api/v1/templates", json=strength())).json()
    owner_archived = (
        await client.post(
            "/api/v1/templates", json=strength("Owner archived", "90.000")
        )
    ).json()
    assert (
        await client.post(f"/api/v1/templates/{owner_archived['id']}/archive")
    ).status_code == 200
    async with db.async_session() as session:
        foreign = Account(
            auth_issuer="https://predicates.example",
            auth_subject="foreign",
            time_zone="UTC",
        )
        session.add(foreign)
        await session.flush()
        foreign_season = HealthSeason(
            account_id=foreign.id, name="Foreign", starts_on=date(2026, 1, 1)
        )
        active = WorkoutTemplate(
            account_id=foreign.id,
            name="Foreign active",
            activity_type="ride",
            prescription={"schema_version": 1},
        )
        archived = WorkoutTemplate(
            account_id=foreign.id,
            name="Foreign archived",
            activity_type="ride",
            prescription={"schema_version": 1},
            archived_at=datetime(2026, 1, 1, tzinfo=UTC),
        )
        session.add_all([foreign_season, active, archived])
        await session.commit()

    attempts = [
        {
            "season_id": owner_season["id"],
            "planned_on": "2026-10-01",
            "template_id": str(active.id),
        },
        {
            "season_id": str(foreign_season.id),
            "planned_on": "2026-10-01",
            "template_id": owner_template["id"],
        },
        {
            "season_id": str(foreign_season.id),
            "planned_on": "2026-10-01",
            "name": "Direct theft",
            "activity_type": "ride",
            "prescription": {"schema_version": 1},
        },
        {
            "season_id": owner_season["id"],
            "planned_on": "2026-10-01",
            "template_id": str(archived.id),
        },
    ]
    for payload in attempts:
        response = await client.post("/api/v1/schedule/workouts", json=payload)
        assert response.status_code == 404
    rest = await client.post(
        "/api/v1/schedule/rest",
        json={"season_id": owner_season["id"], "planned_on": "2026-10-02"},
    )
    assert rest.status_code == 201
    for inaccessible_template_id in (active.id, archived.id, owner_archived["id"]):
        response = await client.post(
            "/api/v1/schedule/workouts",
            json={
                "season_id": owner_season["id"],
                "planned_on": "2026-10-02",
                "template_id": str(inaccessible_template_id),
            },
        )
        assert response.status_code == 404
    week = await client.get("/api/v1/week?starts_on=2026-10-01")
    assert week.status_code == 200
    assert week.json()["days"][0]["planned_workouts"] == []
    assert week.json()["days"][1]["planned_rest"]["id"] == rest.json()["id"]
    async with db.async_session() as session:
        assert (
            await session.scalar(select(func.count()).select_from(PlannedWorkout)) == 0
        )
        assert (
            await session.scalar(select(func.count()).select_from(PlannedRestDay)) == 1
        )


@pytest.mark.anyio
async def test_cross_season_multiple_workouts_and_both_rest_conflict_directions(
    client, monkeypatch
) -> None:
    await sign_in(client, monkeypatch)
    first = await create_season(client, name="First", starts_on="2026-01-01")
    second = await create_season(client, name="Second", starts_on="2026-06-01")
    direct = {
        "planned_on": "2026-10-02",
        "name": "Ride",
        "activity_type": "ride",
        "prescription": {"schema_version": 1},
    }
    for season in (first, second):
        response = await client.post(
            "/api/v1/schedule/workouts",
            json={"season_id": season["id"], **direct},
        )
        assert response.status_code == 201, response.text
    rest_after_plans = await client.post(
        "/api/v1/schedule/rest",
        json={"season_id": second["id"], "planned_on": "2026-10-02"},
    )
    assert rest_after_plans.status_code == 409

    rest = await client.post(
        "/api/v1/schedule/rest",
        json={"season_id": first["id"], "planned_on": "2026-10-03"},
    )
    assert rest.status_code == 201
    plan_after_rest = await client.post(
        "/api/v1/schedule/workouts",
        json={"season_id": second["id"], **direct, "planned_on": "2026-10-03"},
    )
    assert plan_after_rest.status_code == 409

    async with db.async_session() as session:
        foreign = Account(
            auth_issuer="https://control.example",
            auth_subject="control",
            time_zone="UTC",
        )
        session.add(foreign)
        await session.flush()
        foreign_season = HealthSeason(
            account_id=foreign.id, name="Control", starts_on=date(2026, 1, 1)
        )
        session.add(foreign_season)
        await session.flush()
        session.add(
            PlannedRestDay(
                account_id=foreign.id,
                season_id=foreign_season.id,
                planned_on=date(2026, 10, 4),
            )
        )
        await session.commit()
    owner_plan = await client.post(
        "/api/v1/schedule/workouts",
        json={"season_id": first["id"], **direct, "planned_on": "2026-10-04"},
    )
    assert owner_plan.status_code == 201


@pytest.mark.anyio
async def test_cross_season_race_blocks_on_account_and_leaves_one_row(
    client, monkeypatch
) -> None:
    await sign_in(client, monkeypatch)
    workout_season = await create_season(
        client, name="Workout season", starts_on="2026-01-01"
    )
    rest_season = await create_season(
        client, name="Rest season", starts_on="2026-06-01"
    )
    async with db.async_session() as setup:
        account_id = await setup.scalar(select(Account.id))
        assert account_id is not None

    attempts = 0
    both_attempted = asyncio.Event()
    original_lock = ScheduleRepository.lock_account

    async def observed_lock(self, locked_account_id):
        nonlocal attempts
        attempts += 1
        if attempts == 2:
            both_attempted.set()
        return await original_lock(self, locked_account_id)

    monkeypatch.setattr(ScheduleRepository, "lock_account", observed_lock)
    async with db.async_session() as blocker:
        locked = await blocker.scalar(
            select(Account).where(Account.id == account_id).with_for_update()
        )
        assert locked is not None
        calls = [
            asyncio.create_task(
                client.post(
                    "/api/v1/schedule/workouts",
                    json={
                        "season_id": workout_season["id"],
                        "planned_on": "2026-10-05",
                        "name": "Race ride",
                        "activity_type": "ride",
                        "prescription": {"schema_version": 1},
                    },
                )
            ),
            asyncio.create_task(
                client.post(
                    "/api/v1/schedule/rest",
                    json={
                        "season_id": rest_season["id"],
                        "planned_on": "2026-10-05",
                    },
                )
            ),
        ]
        await asyncio.wait_for(both_attempted.wait(), timeout=1)
        assert all(not call.done() for call in calls)
        await blocker.commit()
        responses = await asyncio.gather(*calls)
    assert sorted(response.status_code for response in responses) == [201, 409]
    async with db.async_session() as session:
        workouts = await session.scalar(
            select(func.count())
            .select_from(PlannedWorkout)
            .where(
                PlannedWorkout.account_id == account_id,
                PlannedWorkout.planned_on == date(2026, 10, 5),
            )
        )
        rests = await session.scalar(
            select(func.count())
            .select_from(PlannedRestDay)
            .where(
                PlannedRestDay.account_id == account_id,
                PlannedRestDay.planned_on == date(2026, 10, 5),
            )
        )
        assert workouts is not None and rests is not None
        assert workouts + rests == 1


@pytest.mark.anyio
async def test_week_read_blocks_schedule_transition_until_both_queries_finish(
    client, monkeypatch
) -> None:
    await sign_in(client, monkeypatch)
    season = await create_season(client, name="Read lock", starts_on="2026-01-01")
    plan = (
        await client.post(
            "/api/v1/schedule/workouts",
            json={
                "season_id": season["id"],
                "planned_on": "2026-10-06",
                "name": "Before transition",
                "activity_type": "ride",
                "prescription": {"schema_version": 1},
            },
        )
    ).json()
    async with db.async_session() as setup:
        account_id = await setup.scalar(select(Account.id))
        assert account_id is not None

    workouts_read = asyncio.Event()
    resume_read = asyncio.Event()
    original_list_workouts = ScheduleRepository.list_workouts

    async def pause_after_workout_read(self, *args, **kwargs):
        rows = await original_list_workouts(self, *args, **kwargs)
        workouts_read.set()
        await resume_read.wait()
        return rows

    monkeypatch.setattr(ScheduleRepository, "list_workouts", pause_after_workout_read)
    read_task = asyncio.create_task(client.get("/api/v1/week?starts_on=2026-10-06"))
    await asyncio.wait_for(workouts_read.wait(), timeout=1)

    writer_pid = asyncio.get_running_loop().create_future()

    async def replace_workout_with_rest() -> None:
        async with db.async_session() as session:
            pid = await session.scalar(text("SELECT pg_backend_pid()"))
            assert pid is not None
            writer_pid.set_result(pid)
            locked = await session.scalar(
                select(Account).where(Account.id == account_id).with_for_update()
            )
            assert locked is not None
            saved = await session.get(PlannedWorkout, uuid.UUID(plan["id"]))
            assert saved is not None
            await session.delete(saved)
            session.add(
                PlannedRestDay(
                    account_id=account_id,
                    season_id=uuid.UUID(str(season["id"])),
                    planned_on=date(2026, 10, 6),
                )
            )
            await session.commit()

    async def observe_writer_lock_wait(pid: int) -> bool:
        for _ in range(100):
            async with db.async_session() as observer:
                row = (
                    await observer.execute(
                        text(
                            """
                            SELECT wait_event_type, pg_blocking_pids(pid)
                            FROM pg_stat_activity
                            WHERE pid = :pid
                            """
                        ),
                        {"pid": pid},
                    )
                ).one_or_none()
            if (
                row is not None
                and row.wait_event_type == "Lock"
                and row.pg_blocking_pids
            ):
                return True
            await asyncio.sleep(0.01)
        return False

    transition_task = asyncio.create_task(replace_workout_with_rest())
    blocked = await observe_writer_lock_wait(
        await asyncio.wait_for(writer_pid, timeout=1)
    )
    resume_read.set()
    response = await asyncio.wait_for(read_task, timeout=1)
    await asyncio.wait_for(transition_task, timeout=1)
    assert blocked
    assert response.status_code == 200
    day = response.json()["days"][0]
    assert [item["id"] for item in day["planned_workouts"]] == [plan["id"]]
    assert day["planned_rest"] is None
    after = (await client.get("/api/v1/week?starts_on=2026-10-06")).json()["days"][0]
    assert after["planned_workouts"] == []
    assert after["planned_rest"]["season_id"] == season["id"]


@pytest.mark.anyio
async def test_late_insert_failure_rolls_back_without_schedule_residue(
    client, monkeypatch
) -> None:
    await sign_in(client, monkeypatch)
    season = await create_season(client, name="Rollback", starts_on="2026-01-01")
    async with db.async_session() as setup:
        account_id = await setup.scalar(select(Account.id))
        assert account_id is not None
    original_create = ScheduleRepository.create_workout

    async def fail_after_insert(self, *args, **kwargs):
        plan = await original_create(self, *args, **kwargs)
        assert plan.id is not None
        raise RuntimeError("synthetic late failure")

    monkeypatch.setattr(ScheduleRepository, "create_workout", fail_after_insert)
    with pytest.raises(RuntimeError, match="synthetic late failure"):
        async with db.async_session() as session:
            account = await session.get(Account, account_id)
            assert account is not None
            await ScheduleService(session).create_workout(
                account,
                ScheduleWorkoutCreate(
                    season_id=uuid.UUID(str(season["id"])),
                    planned_on="2026-10-06",
                    name="Must roll back",
                    activity_type="ride",
                    prescription={"schema_version": 1},
                ),
            )
    async with db.async_session() as fresh:
        assert await fresh.scalar(select(func.count()).select_from(PlannedWorkout)) == 0
        assert await fresh.scalar(select(func.count()).select_from(PlannedRestDay)) == 0


@pytest.mark.anyio
async def test_delete_rejects_skipped_plan_without_a_session(
    client, monkeypatch
) -> None:
    await sign_in(client, monkeypatch)
    season = await create_season(client, name="Skipped", starts_on="2026-01-01")
    plan = (
        await client.post(
            "/api/v1/schedule/workouts",
            json={
                "season_id": season["id"],
                "planned_on": "2026-10-07",
                "name": "Skipped ride",
                "activity_type": "ride",
                "prescription": {"schema_version": 1},
            },
        )
    ).json()
    async with db.async_session() as session:
        saved = await session.get(PlannedWorkout, uuid.UUID(plan["id"]))
        assert saved is not None
        saved.outcome = "skipped"
        await session.commit()
        assert (
            await session.scalar(
                select(func.count())
                .select_from(TrainingSession)
                .where(TrainingSession.planned_workout_id == saved.id)
            )
            == 0
        )

    response = await client.delete(f"/api/v1/schedule/workouts/{plan['id']}")
    assert response.status_code == 409
    async with db.async_session() as session:
        assert await session.get(PlannedWorkout, uuid.UUID(plan["id"])) is not None


@pytest.mark.anyio
async def test_delete_guards_null_outcome_link_and_inaccessible_ids(
    client, monkeypatch
) -> None:
    await sign_in(client, monkeypatch)
    season = await create_season(client, name="Delete", starts_on="2026-01-01")
    plan = (
        await client.post(
            "/api/v1/schedule/workouts",
            json={
                "season_id": season["id"],
                "planned_on": "2026-10-07",
                "name": "Linked but null",
                "activity_type": "ride",
                "prescription": {"schema_version": 1},
            },
        )
    ).json()
    unrelated = (
        await client.post(
            "/api/v1/schedule/workouts",
            json={
                "season_id": season["id"],
                "planned_on": "2026-10-08",
                "name": "Unrelated",
                "activity_type": "ride",
                "prescription": {"schema_version": 1, "duration_minutes": 20},
            },
        )
    ).json()
    async with db.async_session() as session:
        account = await session.scalar(select(Account))
        assert account is not None
        linked = TrainingSession(
            account_id=account.id,
            season_id=uuid.UUID(str(season["id"])),
            planned_workout_id=uuid.UUID(plan["id"]),
            performed_on=date(2026, 10, 7),
            name="Actual ride",
            activity_type="ride",
            performance={
                "schema_version": 1,
                "duration_minutes": 18,
                "distance": {"value": "4.250", "unit": "mi"},
            },
        )
        foreign = Account(
            auth_issuer="https://deletes.example",
            auth_subject="foreign",
            time_zone="UTC",
        )
        session.add_all([linked, foreign])
        await session.flush()
        foreign_season = HealthSeason(
            account_id=foreign.id, name="Foreign", starts_on=date(2026, 1, 1)
        )
        session.add(foreign_season)
        await session.flush()
        foreign_plan = PlannedWorkout(
            account_id=foreign.id,
            season_id=foreign_season.id,
            planned_on=date(2026, 10, 7),
            name="Foreign",
            activity_type="ride",
            prescription={"schema_version": 1},
        )
        foreign_rest = PlannedRestDay(
            account_id=foreign.id,
            season_id=foreign_season.id,
            planned_on=date(2026, 10, 8),
        )
        session.add_all([foreign_plan, foreign_rest])
        await session.commit()
        linked_id = linked.id

    assert (
        await client.delete(f"/api/v1/schedule/workouts/{plan['id']}")
    ).status_code == 409
    for path in [
        f"/api/v1/schedule/workouts/{uuid.uuid4()}",
        f"/api/v1/schedule/workouts/{foreign_plan.id}",
        f"/api/v1/schedule/rest/{uuid.uuid4()}",
        f"/api/v1/schedule/rest/{foreign_rest.id}",
    ]:
        assert (await client.delete(path)).status_code == 404
    async with db.async_session() as session:
        saved_actual = await session.get(TrainingSession, linked_id)
        saved_unrelated = await session.get(PlannedWorkout, uuid.UUID(unrelated["id"]))
        assert saved_actual is not None and saved_unrelated is not None
        assert json.dumps(
            saved_actual.performance, sort_keys=True, separators=(",", ":")
        ) == (
            '{"distance":{"unit":"mi","value":"4.250"},'
            '"duration_minutes":18,"schema_version":1}'
        )
        assert saved_unrelated.name == "Unrelated"


@pytest.mark.anyio
async def test_recreate_uses_changed_template_snapshot_and_archive_preserves_it(
    client, monkeypatch
) -> None:
    await sign_in(client, monkeypatch)
    season = await create_season(client, name="Snapshot", starts_on="2026-01-01")
    template = (await client.post("/api/v1/templates", json=strength())).json()
    first = (
        await client.post(
            "/api/v1/schedule/workouts",
            json={
                "season_id": season["id"],
                "planned_on": "2026-10-09",
                "template_id": template["id"],
            },
        )
    ).json()
    assert (
        await client.delete(f"/api/v1/schedule/workouts/{first['id']}")
    ).status_code == 204
    changed = strength("Strength changed", "111.125")
    assert (
        await client.patch(f"/api/v1/templates/{template['id']}", json=changed)
    ).status_code == 200
    recreated = (
        await client.post(
            "/api/v1/schedule/workouts",
            json={
                "season_id": season["id"],
                "planned_on": "2026-10-09",
                "template_id": template["id"],
            },
        )
    ).json()
    assert recreated["id"] != first["id"]
    assert recreated["template_id"] == template["id"]
    assert recreated["name"] == "Strength changed"
    assert recreated["activity_type"] == "strength"
    assert recreated["prescription"] == changed["prescription"]
    assert (
        recreated["prescription"]["exercises"][0]["sets"][0]["load"]["value"]
        == "111.125"
    )
    assert (
        await client.post(f"/api/v1/templates/{template['id']}/archive")
    ).status_code == 200
    fresh = (await client.get("/api/v1/week?starts_on=2026-10-09")).json()
    assert fresh["days"][0]["planned_workouts"] == [recreated]


@pytest.mark.anyio
async def test_both_midnight_directions_exact_week_and_clock_advance_stay_unrecorded(
    client, monkeypatch
) -> None:
    await sign_in(client, monkeypatch)
    season = await create_season(client, name="Clock", starts_on="2026-01-01")
    await select_current(client, str(season["id"]))
    assert (
        await client.patch("/api/v1/account", json={"time_zone": "America/Los_Angeles"})
    ).status_code == 200
    monkeypatch.setattr(
        "koach.services.schedule.utc_now",
        lambda: datetime(2026, 9, 21, 0, 30, tzinfo=UTC),
    )
    assert (await client.get("/api/v1/today")).json()["local_date"] == "2026-09-20"

    assert (
        await client.patch("/api/v1/account", json={"time_zone": "Asia/Tokyo"})
    ).status_code == 200
    monkeypatch.setattr(
        "koach.services.schedule.utc_now",
        lambda: datetime(2026, 9, 20, 15, 30, tzinfo=UTC),
    )
    today = (await client.get("/api/v1/today")).json()
    assert today["local_date"] == "2026-09-21"
    week = (await client.get("/api/v1/week")).json()
    assert [day["date"] for day in week["days"]] == [
        "2026-09-21",
        "2026-09-22",
        "2026-09-23",
        "2026-09-24",
        "2026-09-25",
        "2026-09-26",
        "2026-09-27",
    ]
    plan = (
        await client.post(
            "/api/v1/schedule/workouts",
            json={
                "season_id": season["id"],
                "planned_on": "2026-09-21",
                "name": "Still unanswered",
                "activity_type": "ride",
                "prescription": {"schema_version": 1},
            },
        )
    ).json()
    monkeypatch.setattr(
        "koach.services.schedule.utc_now",
        lambda: datetime(2026, 10, 1, 12, 0, tzinfo=UTC),
    )
    old_week = (await client.get("/api/v1/week?starts_on=2026-09-21")).json()
    persisted = old_week["days"][0]["planned_workouts"][0]
    assert persisted["id"] == plan["id"] and persisted["outcome"] is None
    async with db.async_session() as session:
        assert (
            await session.scalar(select(func.count()).select_from(TrainingSession)) == 0
        )


@pytest.mark.anyio
async def test_week_combines_all_owner_seasons_current_goals_rest_and_empty_days(
    client, monkeypatch
) -> None:
    await sign_in(client, monkeypatch)
    prior = await create_season(client, name="Prior", starts_on="2026-01-01")
    current = await create_season(client, name="Current", starts_on="2026-06-01")
    await select_current(client, str(current["id"]))
    goal_with_strategy = await client.post(
        f"/api/v1/seasons/{current['id']}/goals",
        json={"description": "Ride steadily", "strategy": "Keep rides easy"},
    )
    goal_without_strategy = await client.post(
        f"/api/v1/seasons/{current['id']}/goals",
        json={"description": "Sleep consistently", "strategy": ""},
    )
    assert goal_with_strategy.status_code == goal_without_strategy.status_code == 201
    created = []
    for season, name, distance in [
        (prior, "Prior ride", "10.125"),
        (current, "Current ride", "12.250"),
    ]:
        response = await client.post(
            "/api/v1/schedule/workouts",
            json={
                "season_id": season["id"],
                "planned_on": "2026-11-01",
                "name": name,
                "activity_type": "ride",
                "prescription": {
                    "schema_version": 1,
                    "duration_minutes": 45,
                    "distance": {"value": distance, "unit": "mi"},
                },
            },
        )
        assert response.status_code == 201, response.text
        body = response.json()
        assert set(body) == {
            "id",
            "season_id",
            "season_name",
            "template_id",
            "planned_on",
            "name",
            "activity_type",
            "prescription",
            "outcome",
            "outcome_note",
            "actual_session",
        }
        assert body["template_id"] is None
        created.append(body)
    rest = await client.post(
        "/api/v1/schedule/rest",
        json={"season_id": prior["id"], "planned_on": "2026-11-02"},
    )
    assert rest.status_code == 201

    async with db.async_session() as session:
        owner_id = await session.scalar(select(Account.id))
        assert owner_id is not None
        direct_row = await session.get(PlannedWorkout, uuid.UUID(created[1]["id"]))
        assert direct_row is not None
        assert direct_row.template_id is None
        assert direct_row.name == "Current ride"
        assert direct_row.activity_type == "ride"
        assert direct_row.prescription == {
            "schema_version": 1,
            "duration_minutes": 45,
            "distance": {"value": "12.250", "unit": "mi"},
        }
        foreign = Account(
            auth_issuer="https://week.example", auth_subject="foreign", time_zone="UTC"
        )
        session.add(foreign)
        await session.flush()
        foreign_season = HealthSeason(
            account_id=foreign.id, name="Hidden", starts_on=date(2026, 1, 1)
        )
        session.add(foreign_season)
        await session.flush()
        session.add_all(
            [
                PlannedWorkout(
                    account_id=foreign.id,
                    season_id=foreign_season.id,
                    planned_on=date(2026, 11, 1),
                    name="Hidden ride",
                    activity_type="ride",
                    prescription={"schema_version": 1},
                ),
                PlannedRestDay(
                    account_id=foreign.id,
                    season_id=foreign_season.id,
                    planned_on=date(2026, 11, 3),
                ),
            ]
        )
        await session.commit()

    week = (await client.get("/api/v1/week?starts_on=2026-11-01")).json()
    assert week["starts_on"] == "2026-11-01" and week["ends_on"] == "2026-11-07"
    assert week["current_season"]["id"] == current["id"]
    assert [
        (goal["description"], goal["strategy"])
        for goal in week["current_season"]["goals"]
    ] == [
        ("Ride steadily", "Keep rides easy"),
        ("Sleep consistently", None),
    ]
    assert [plan["name"] for plan in week["days"][0]["planned_workouts"]] == [
        "Prior ride",
        "Current ride",
    ]
    assert week["days"][1]["planned_rest"]["season_name"] == "Prior"
    assert week["days"][2]["planned_workouts"] == []
    assert week["days"][2]["planned_rest"] is None
    assert "Hidden ride" not in json.dumps(week)
    assert "Hidden" not in json.dumps(week)

    await select_current(client, str(prior["id"]))
    switched = (await client.get("/api/v1/week?starts_on=2026-11-01")).json()
    assert switched["current_season"]["id"] == prior["id"]
    assert [plan["name"] for plan in switched["days"][0]["planned_workouts"]] == [
        "Prior ride",
        "Current ride",
    ]
