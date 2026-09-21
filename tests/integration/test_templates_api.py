# ruff: noqa: F811 -- imported pytest fixtures are intentionally injected by name.
from __future__ import annotations

import uuid
from datetime import UTC, date, datetime

import pytest
from sqlalchemy import select

from koach import db
from koach.config import settings
from koach.models import Account, HealthSeason, PlannedWorkout, WorkoutTemplate
from tests.integration.test_seasons_api import client, season_app, sign_in  # noqa: F401


def strength(name: str = "Strength A", load: str = "100.500") -> dict[str, object]:
    return {
        "name": name,
        "activity_type": "strength",
        "prescription": {
            "schema_version": 1,
            "exercises": [
                {
                    "name": "Squat",
                    "sets": [
                        {
                            "reps": 5,
                            "load": {"value": load, "unit": "kg", "basis": "total"},
                        },
                        {"reps": 3},
                    ],
                },
                {"name": "Bench", "sets": [{"reps": 8}]},
            ],
        },
    }


@pytest.mark.anyio
async def test_create_list_edit_archive_round_trip(client, monkeypatch) -> None:
    await sign_in(client, monkeypatch)
    created = await client.post("/api/v1/templates", json=strength())
    assert created.status_code == 201, created.text
    template = created.json()
    assert template["name"] == "Strength A"
    assert (
        template["prescription"]["exercises"][0]["sets"][0]["load"]["value"]
        == "100.500"
    )
    ride = await client.post(
        "/api/v1/templates",
        json={
            "name": "Easy ride",
            "activity_type": "ride",
            "prescription": {
                "schema_version": 1,
                "duration_minutes": 45,
                "distance": {"value": "12.250", "unit": "mi"},
            },
        },
    )
    assert ride.status_code == 201
    assert ride.json()["prescription"] == {
        "schema_version": 1,
        "duration_minutes": 45,
        "distance": {"value": "12.250", "unit": "mi"},
    }
    assert [
        item["name"] for item in (await client.get("/api/v1/templates")).json()
    ] == ["Easy ride", "Strength A"]

    edited = await client.patch(
        f"/api/v1/templates/{template['id']}",
        json=strength("Strength B", "102.250"),
    )
    assert edited.status_code == 200, edited.text
    assert edited.json()["id"] == template["id"]
    assert (
        edited.json()["prescription"]["exercises"][0]["sets"][0]["load"]["value"]
        == "102.250"
    )
    failed = await client.patch(
        f"/api/v1/templates/{template['id']}",
        json={"activity_type": "ride", "prescription": strength()["prescription"]},
    )
    assert failed.status_code == 422
    assert (await client.get(f"/api/v1/templates/{template['id']}")).json()[
        "name"
    ] == "Strength B"

    archived = await client.post(f"/api/v1/templates/{template['id']}/archive")
    assert archived.status_code == 200
    assert archived.json()["archived_at"] is not None
    again = await client.post(f"/api/v1/templates/{template['id']}/archive")
    assert again.status_code == 200
    assert again.json()["archived_at"] == archived.json()["archived_at"]
    assert [
        item["name"] for item in (await client.get("/api/v1/templates")).json()
    ] == ["Easy ride"]
    all_items = (await client.get("/api/v1/templates?include_archived=true")).json()
    assert [item["name"] for item in all_items] == ["Easy ride", "Strength B"]
    assert (await client.get(f"/api/v1/templates/{template['id']}")).status_code == 200
    async with db.async_session() as session:
        persisted = await session.get(WorkoutTemplate, uuid.UUID(template["id"]))
        persisted_ride = await session.get(
            WorkoutTemplate, uuid.UUID(ride.json()["id"])
        )
        assert persisted is not None
        assert persisted_ride is not None
        assert (
            persisted.prescription == strength("Strength B", "102.250")["prescription"]
        )
        assert persisted_ride.prescription == {
            "schema_version": 1,
            "duration_minutes": 45,
            "distance": {"value": "12.250", "unit": "mi"},
        }


@pytest.mark.anyio
async def test_edit_preserves_id_and_count_while_replacing_order_and_activity(
    client, monkeypatch
) -> None:
    await sign_in(client, monkeypatch)
    created = (await client.post("/api/v1/templates", json=strength())).json()
    template_id = created["id"]
    reordered = {
        "name": "Strength reordered",
        "activity_type": "strength",
        "prescription": {
            "schema_version": 1,
            "duration_minutes": 75,
            "exercises": [
                {
                    "name": "Bench",
                    "sets": [
                        {
                            "reps": 6,
                            "load": {
                                "value": "42.250",
                                "unit": "lb",
                                "basis": "per_hand",
                            },
                        },
                        {"reps": 8},
                    ],
                },
                {
                    "name": "Deadlift",
                    "sets": [
                        {
                            "reps": 3,
                            "load": {
                                "value": "150.000",
                                "unit": "kg",
                                "basis": "total",
                            },
                        }
                    ],
                },
            ],
        },
    }
    edited = await client.patch(f"/api/v1/templates/{template_id}", json=reordered)
    assert edited.status_code == 200, edited.text
    assert edited.json()["id"] == template_id
    assert edited.json()["prescription"] == reordered["prescription"]
    assert len((await client.get("/api/v1/templates")).json()) == 1

    ride = {
        "name": "Long easy ride",
        "activity_type": "ride",
        "prescription": {
            "schema_version": 1,
            "duration_minutes": 60,
            "distance": {"value": "25.125", "unit": "km"},
        },
    }
    switched = await client.patch(f"/api/v1/templates/{template_id}", json=ride)
    assert switched.status_code == 200
    assert switched.json() == {
        "id": template_id,
        **ride,
        "archived_at": None,
    }
    fresh = (await client.get(f"/api/v1/templates/{template_id}")).json()
    assert fresh == switched.json()
    async with db.async_session() as session:
        persisted = await session.get(WorkoutTemplate, uuid.UUID(template_id))
        assert persisted is not None
        assert persisted.activity_type == "ride"
        assert persisted.prescription == ride["prescription"]


@pytest.mark.anyio
@pytest.mark.parametrize(
    "invalid",
    [
        {"name": ""},
        {"activity_type": "ride"},
        {"activity_type": "ride", "prescription": strength()["prescription"]},
        {
            "activity_type": "strength",
            "prescription": {"schema_version": 1, "exercises": [], "future": True},
        },
        {
            "activity_type": "strength",
            "prescription": {
                "schema_version": 1,
                "exercises": [{"name": "Squat", "sets": [{"reps": "5"}]}],
            },
        },
        {
            "activity_type": "ride",
            "prescription": {
                "schema_version": 1,
                "distance": {"value": "1.1234", "unit": "km"},
            },
        },
    ],
)
async def test_invalid_edits_leave_api_and_jsonb_unchanged(
    client, monkeypatch, invalid
) -> None:
    await sign_in(client, monkeypatch)
    created = (await client.post("/api/v1/templates", json=strength())).json()
    template_id = created["id"]
    response = await client.patch(f"/api/v1/templates/{template_id}", json=invalid)
    assert response.status_code == 422
    assert (await client.get(f"/api/v1/templates/{template_id}")).json() == created
    async with db.async_session() as session:
        persisted = await session.get(WorkoutTemplate, uuid.UUID(template_id))
        assert persisted is not None
        assert persisted.name == created["name"]
        assert persisted.activity_type == created["activity_type"]
        assert persisted.prescription == created["prescription"]


@pytest.mark.anyio
async def test_all_routes_require_authentication(client) -> None:
    template_id = uuid.uuid4()
    calls = [
        ("get", "/api/v1/templates", None),
        ("get", "/api/v1/templates?include_archived=true", None),
        ("post", "/api/v1/templates", strength()),
        ("get", f"/api/v1/templates/{template_id}", None),
        ("patch", f"/api/v1/templates/{template_id}", {"name": "No"}),
        ("post", f"/api/v1/templates/{template_id}/archive", None),
    ]
    for method, url, body in calls:
        response = await client.request(method, url, json=body)
        assert response.status_code == 401


@pytest.mark.anyio
async def test_foreign_templates_are_not_exposed_or_mutated(
    client, monkeypatch
) -> None:
    await sign_in(client, monkeypatch)
    async with db.async_session() as session:
        foreign = Account(
            auth_issuer="foreign", auth_subject="foreign", time_zone="UTC"
        )
        session.add(foreign)
        await session.flush()
        template = WorkoutTemplate(
            account_id=foreign.id,
            name="Private",
            activity_type="ride",
            prescription={"schema_version": 1},
        )
        session.add(template)
        archived = WorkoutTemplate(
            account_id=foreign.id,
            name="Archived private",
            activity_type="ride",
            prescription={"schema_version": 1},
            archived_at=datetime.now(UTC),
        )
        session.add(archived)
        await session.commit()
        foreign_id = template.id
        archived_id = archived.id
    for inaccessible_id in (foreign_id, archived_id):
        for method, body in [("get", None), ("patch", {"name": "Stolen"})]:
            response = await client.request(
                method, f"/api/v1/templates/{inaccessible_id}", json=body
            )
            assert response.status_code == 404
        assert (
            await client.post(f"/api/v1/templates/{inaccessible_id}/archive")
        ).status_code == 404
    assert (await client.get("/api/v1/templates?include_archived=true")).json() == []
    forged = await client.post(
        "/api/v1/templates", json=strength() | {"account_id": str(foreign.id)}
    )
    assert forged.status_code == 422
    async with db.async_session() as session:
        saved = await session.get(WorkoutTemplate, foreign_id)
        saved_archived = await session.get(WorkoutTemplate, archived_id)
        assert (
            saved is not None and saved.name == "Private" and saved.archived_at is None
        )
        assert saved_archived is not None and saved_archived.name == "Archived private"


@pytest.mark.anyio
async def test_cross_season_snapshots_survive_edit_and_archive(
    client, monkeypatch
) -> None:
    await sign_in(client, monkeypatch)
    template = (await client.post("/api/v1/templates", json=strength())).json()
    original = template["prescription"]
    async with db.async_session() as session:
        account_id = await session.scalar(
            select(Account.id).where(Account.auth_issuer == settings.owner_oidc_issuer)
        )
        assert account_id is not None
        seasons = [
            HealthSeason(account_id=account_id, name=name, starts_on=start)
            for name, start in [("One", date(2026, 1, 1)), ("Two", date(2026, 4, 1))]
        ]
        session.add_all(seasons)
        await session.flush()
        plans = [
            PlannedWorkout(
                account_id=account_id,
                season_id=season.id,
                template_id=uuid.UUID(template["id"]),
                planned_on=season.starts_on,
                name=template["name"],
                activity_type=template["activity_type"],
                prescription=original,
            )
            for season in seasons
        ]
        session.add_all(plans)
        await session.commit()
        plan_ids = [plan.id for plan in plans]
    assert (
        await client.patch(
            f"/api/v1/templates/{template['id']}", json=strength("Changed", "110")
        )
    ).status_code == 200
    assert (
        await client.post(f"/api/v1/templates/{template['id']}/archive")
    ).status_code == 200
    async with db.async_session() as session:
        saved = [await session.get(PlannedWorkout, plan_id) for plan_id in plan_ids]
        assert all(
            plan is not None
            and str(plan.template_id) == template["id"]
            and plan.name == "Strength A"
            and plan.prescription == original
            for plan in saved
        )
