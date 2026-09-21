# ruff: noqa: F811 -- imported pytest fixtures are intentionally injected by name.
from __future__ import annotations

import asyncio
import json
import uuid
from datetime import UTC, date, datetime

import pytest
from sqlalchemy import func, select

from koach import db
from koach.dtos.schedule import PlannedRestCreate, ScheduleWorkoutCreate
from koach.models import (
    Account,
    HealthSeason,
    PlannedRestDay,
    PlannedWorkout,
    TrainingSession,
    WorkoutTemplate,
)
from koach.services.schedule import ScheduleConflictError, ScheduleService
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
async def test_template_and_direct_schedule_round_trip_and_snapshot(
    client, monkeypatch
) -> None:
    await sign_in(client, monkeypatch)
    season = await create_season(client, name="Build", starts_on="2026-09-01")
    await select_current(client, str(season["id"]))
    template = (await client.post("/api/v1/templates", json=strength())).json()

    copied = await client.post(
        "/api/v1/schedule/workouts",
        json={
            "season_id": season["id"],
            "planned_on": "2026-09-21",
            "template_id": template["id"],
        },
    )
    assert copied.status_code == 201, copied.text
    assert copied.json()["prescription"] == template["prescription"]
    assert copied.json()["season_name"] == "Build"
    direct = await client.post(
        "/api/v1/schedule/workouts",
        json={
            "season_id": season["id"],
            "planned_on": "2026-09-21",
            "name": "Easy ride",
            "activity_type": "ride",
            "prescription": {
                "schema_version": 1,
                "duration_minutes": 45,
                "distance": {"value": "12.250", "unit": "mi"},
            },
        },
    )
    assert direct.status_code == 201, direct.text
    assert direct.json()["template_id"] is None
    assert direct.json()["prescription"]["distance"]["value"] == "12.250"

    assert (
        await client.patch(
            f"/api/v1/templates/{template['id']}",
            json=strength("Changed", "120.000"),
        )
    ).status_code == 200
    week = (await client.get("/api/v1/week?starts_on=2026-09-21")).json()
    assert len(week["days"]) == 7
    assert [item["name"] for item in week["days"][0]["planned_workouts"]] == [
        "Strength A",
        "Easy ride",
    ]
    assert (
        week["days"][0]["planned_workouts"][0]["prescription"]
        == template["prescription"]
    )
    assert all(
        not day["planned_workouts"] and day["planned_rest"] is None
        for day in week["days"][1:]
    )

    assert (
        await client.post(
            "/api/v1/schedule/rest",
            json={"season_id": season["id"], "planned_on": "2026-09-21"},
        )
    ).status_code == 409
    assert (
        await client.delete(f"/api/v1/schedule/workouts/{copied.json()['id']}")
    ).status_code == 204
    assert (
        await client.delete(f"/api/v1/schedule/workouts/{direct.json()['id']}")
    ).status_code == 204
    rest = await client.post(
        "/api/v1/schedule/rest",
        json={"season_id": season["id"], "planned_on": "2026-09-21"},
    )
    assert rest.status_code == 201
    assert (
        await client.post(
            "/api/v1/schedule/workouts",
            json={
                "season_id": season["id"],
                "planned_on": "2026-09-21",
                "template_id": template["id"],
            },
        )
    ).status_code == 409
    assert (
        await client.delete(f"/api/v1/schedule/rest/{rest.json()['id']}")
    ).status_code == 204


@pytest.mark.anyio
async def test_archived_foreign_resources_and_all_routes_are_private(
    client, monkeypatch
) -> None:
    unauthenticated_calls = [
        ("GET", "/api/v1/today", None),
        ("GET", "/api/v1/week", None),
        ("GET", "/api/v1/week?starts_on=2026-09-21", None),
        ("POST", "/api/v1/schedule/workouts", {}),
        ("POST", "/api/v1/schedule/rest", {}),
        ("DELETE", f"/api/v1/schedule/workouts/{uuid.uuid4()}", None),
        ("DELETE", f"/api/v1/schedule/rest/{uuid.uuid4()}", None),
    ]
    for method, path, payload in unauthenticated_calls:
        response = await client.request(method, path, json=payload)
        assert response.status_code == 401

    await sign_in(client, monkeypatch)
    owner_season = await create_season(client, name="Owner", starts_on="2026-01-01")
    owner_template = (await client.post("/api/v1/templates", json=strength())).json()
    assert (
        await client.post(f"/api/v1/templates/{owner_template['id']}/archive")
    ).status_code == 200
    async with db.async_session() as session:
        foreign = Account(
            auth_issuer="https://foreign.example",
            auth_subject="foreign",
            time_zone="UTC",
        )
        session.add(foreign)
        await session.flush()
        foreign_season = HealthSeason(
            account_id=foreign.id, name="Hidden", starts_on=date(2026, 1, 1)
        )
        foreign_template = WorkoutTemplate(
            account_id=foreign.id,
            name="Hidden",
            activity_type="ride",
            prescription={"schema_version": 1},
        )
        session.add_all([foreign_season, foreign_template])
        await session.commit()
    for season_id, template_id in [
        (owner_season["id"], owner_template["id"]),
        (str(foreign_season.id), str(foreign_template.id)),
    ]:
        response = await client.post(
            "/api/v1/schedule/workouts",
            json={
                "season_id": season_id,
                "planned_on": "2026-09-21",
                "template_id": template_id,
            },
        )
        assert response.status_code == 404
    assert (
        await client.post(
            "/api/v1/schedule/rest",
            json={
                "season_id": str(foreign_season.id),
                "planned_on": "2026-09-21",
            },
        )
    ).status_code == 404


@pytest.mark.anyio
async def test_today_uses_account_zone_and_keeps_previous_season_commitment(
    client, monkeypatch
) -> None:
    await sign_in(client, monkeypatch)
    prior = await create_season(client, name="Prior", starts_on="2026-01-01")
    current = await create_season(client, name="Current", starts_on="2026-09-01")
    await select_current(client, str(current["id"]))
    assert (
        await client.post(
            f"/api/v1/seasons/{current['id']}/goals",
            json={"description": "Ride steadily", "strategy": "Keep rides easy"},
        )
    ).status_code == 201
    assert (
        await client.patch("/api/v1/account", json={"time_zone": "America/Los_Angeles"})
    ).status_code == 200
    plan = await client.post(
        "/api/v1/schedule/workouts",
        json={
            "season_id": prior["id"],
            "planned_on": "2026-09-20",
            "name": "Previous-season ride",
            "activity_type": "ride",
            "prescription": {"schema_version": 1, "duration_minutes": 30},
        },
    )
    assert plan.status_code == 201
    monkeypatch.setattr(
        "koach.services.schedule.utc_now",
        lambda: datetime(2026, 9, 21, 0, 30, tzinfo=UTC),
    )
    today = (await client.get("/api/v1/today")).json()
    assert today["local_date"] == "2026-09-20"
    assert today["current_season"]["name"] == "Current"
    assert today["current_season"]["goals"][0] == {
        "id": today["current_season"]["goals"][0]["id"],
        "season_id": current["id"],
        "description": "Ride steadily",
        "strategy": "Keep rides easy",
    }
    assert today["day"]["planned_workouts"][0]["season_name"] == "Prior"


@pytest.mark.anyio
async def test_delete_guards_recorded_plan_and_rest_removal_preserves_actual(
    client, monkeypatch
) -> None:
    await sign_in(client, monkeypatch)
    season = await create_season(client, name="Keep", starts_on="2026-01-01")
    plan = (
        await client.post(
            "/api/v1/schedule/workouts",
            json={
                "season_id": season["id"],
                "planned_on": "2026-09-20",
                "name": "Ride",
                "activity_type": "ride",
                "prescription": {"schema_version": 1},
            },
        )
    ).json()
    async with db.async_session() as session:
        owner = await session.scalar(select(Account))
        assert owner is not None
        saved = await session.get(PlannedWorkout, uuid.UUID(plan["id"]))
        assert saved is not None
        saved.outcome = "completed"
        actual = TrainingSession(
            account_id=owner.id,
            season_id=saved.season_id,
            planned_workout_id=saved.id,
            performed_on=date(2026, 9, 20),
            name="Ride",
            activity_type="ride",
            performance={"schema_version": 1},
        )
        session.add(actual)
        await session.commit()
        actual_id = actual.id
    response = await client.delete(f"/api/v1/schedule/workouts/{plan['id']}")
    assert response.status_code == 409

    rest = (
        await client.post(
            "/api/v1/schedule/rest",
            json={"season_id": season["id"], "planned_on": "2026-09-21"},
        )
    ).json()
    async with db.async_session() as session:
        owner = await session.scalar(select(Account))
        assert owner is not None
        spontaneous = TrainingSession(
            account_id=owner.id,
            season_id=uuid.UUID(str(season["id"])),
            performed_on=date(2026, 9, 21),
            name="Walk",
            activity_type="walk",
            performance={
                "schema_version": 1,
                "duration_minutes": 37,
                "distance": {"value": "2.750", "unit": "mi"},
            },
            note="Stayed easy",
        )
        session.add(spontaneous)
        await session.commit()
        spontaneous_id = spontaneous.id
        spontaneous_before = json.dumps(
            {
                "performed_on": spontaneous.performed_on.isoformat(),
                "name": spontaneous.name,
                "activity_type": spontaneous.activity_type,
                "performance": spontaneous.performance,
                "note": spontaneous.note,
            },
            sort_keys=True,
            separators=(",", ":"),
        )
    assert (
        await client.delete(f"/api/v1/schedule/rest/{rest['id']}")
    ).status_code == 204
    async with db.async_session() as session:
        assert await session.get(TrainingSession, actual_id) is not None
        saved_spontaneous = await session.get(TrainingSession, spontaneous_id)
        assert saved_spontaneous is not None
        assert (
            json.dumps(
                {
                    "performed_on": saved_spontaneous.performed_on.isoformat(),
                    "name": saved_spontaneous.name,
                    "activity_type": saved_spontaneous.activity_type,
                    "performance": saved_spontaneous.performance,
                    "note": saved_spontaneous.note,
                },
                sort_keys=True,
                separators=(",", ":"),
            )
            == spontaneous_before
        )


@pytest.mark.anyio
async def test_competing_rest_and_workout_leave_one_valid_schedule(
    client, monkeypatch
) -> None:
    await sign_in(client, monkeypatch)
    season = await create_season(client, name="Race", starts_on="2026-01-01")
    season_id = uuid.UUID(str(season["id"]))
    async with db.async_session() as setup:
        account_id = await setup.scalar(select(Account.id))
        assert account_id is not None

    async def create_workout():
        async with db.async_session() as session:
            account = await session.get(Account, account_id)
            assert account is not None
            return await ScheduleService(session).create_workout(
                account,
                ScheduleWorkoutCreate(
                    season_id=season_id,
                    planned_on="2026-09-22",
                    name="Direct",
                    activity_type="ride",
                    prescription={"schema_version": 1},
                ),
            )

    async def create_rest():
        async with db.async_session() as session:
            account = await session.get(Account, account_id)
            assert account is not None
            return await ScheduleService(session).create_rest(
                account,
                PlannedRestCreate(season_id=season_id, planned_on="2026-09-22"),
            )

    results = await asyncio.gather(
        create_workout(), create_rest(), return_exceptions=True
    )
    assert sum(isinstance(result, ScheduleConflictError) for result in results) == 1
    async with db.async_session() as session:
        workouts = await session.scalar(
            select(func.count())
            .select_from(PlannedWorkout)
            .where(PlannedWorkout.planned_on == date(2026, 9, 22))
        )
        rests = await session.scalar(
            select(func.count())
            .select_from(PlannedRestDay)
            .where(PlannedRestDay.planned_on == date(2026, 9, 22))
        )
        assert workouts is not None and rests is not None
        assert workouts + rests == 1
