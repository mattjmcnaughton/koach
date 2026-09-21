from __future__ import annotations

import asyncio
import uuid
from datetime import date
from typing import TYPE_CHECKING

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from koach import db
from koach.app import create_app
from koach.auth import AuthIdentity
from koach.config import settings
from koach.models import Account, HealthSeason, PlannedWorkout, TrainingSession
from koach.services.seasons import SeasonService

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Generator

    from fastapi import FastAPI


class StubOAuthClient:
    async def authorize_access_token(self, _request):
        return {"userinfo": {"iss": "stub", "sub": "stub"}}


@pytest.fixture
def season_app(
    isolated_database: str, monkeypatch: pytest.MonkeyPatch
) -> Generator[FastAPI]:
    engine = create_async_engine(isolated_database, poolclass=NullPool)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(db, "async_session", session_factory)
    yield create_app()
    asyncio.run(engine.dispose())


@pytest.fixture
async def client(season_app: FastAPI) -> AsyncGenerator[AsyncClient]:
    async with AsyncClient(
        transport=ASGITransport(app=season_app), base_url="http://test"
    ) as value:
        yield value


async def sign_in(client: AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    identity = AuthIdentity(settings.owner_oidc_issuer, settings.owner_oidc_subject)
    monkeypatch.setattr(
        "koach.routers.auth.oauth.create_client", lambda _provider: StubOAuthClient()
    )
    monkeypatch.setattr("koach.routers.auth.fetch_identity", lambda _token: identity)
    assert (
        await client.get("/auth/callback", follow_redirects=False)
    ).status_code == 303


async def create_season(
    client: AsyncClient,
    *,
    name: str,
    starts_on: str,
    ends_on: str | None = None,
) -> dict[str, object]:
    response = await client.post(
        "/api/v1/seasons",
        json={"name": name, "starts_on": starts_on, "ends_on": ends_on},
    )
    assert response.status_code == 201, response.text
    return response.json()


@pytest.mark.anyio
async def test_season_and_goals_round_trip_edit_and_do_not_copy(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    await sign_in(client, monkeypatch)
    season = await create_season(
        client, name="  2026 Q3 ", starts_on="2026-07-01", ends_on="2026-09-30"
    )
    first_goal = await client.post(
        f"/api/v1/seasons/{season['id']}/goals",
        json={
            "description": "Cut out alcohol",
            "strategy": "Make an alcohol-free drink the default.",
        },
    )
    second_goal = await client.post(
        f"/api/v1/seasons/{season['id']}/goals",
        json={
            "description": "Start cycling",
            "strategy": "Build consistency through short rides.",
        },
    )
    assert first_goal.status_code == second_goal.status_code == 201

    detail = (await client.get(f"/api/v1/seasons/{season['id']}")).json()
    assert detail["name"] == "2026 Q3"
    assert [goal["description"] for goal in detail["goals"]] == [
        "Cut out alcohol",
        "Start cycling",
    ]
    goal_id = second_goal.json()["id"]
    edited = await client.patch(
        f"/api/v1/seasons/{season['id']}/goals/{goal_id}",
        json={"description": "Start cycling outdoors", "strategy": "  "},
    )
    assert edited.status_code == 200
    assert edited.json()["strategy"] is None

    assert (
        await client.patch(
            f"/api/v1/seasons/{season['id']}",
            json={
                "name": "2026 summer",
                "starts_on": "2026-07-01",
                "ends_on": None,
            },
        )
    ).status_code == 200
    another = await create_season(client, name="2026 Q4", starts_on="2026-10-01")
    assert (await client.get(f"/api/v1/seasons/{another['id']}")).json()["goals"] == []


@pytest.mark.anyio
async def test_authentication_and_owner_scoping_return_404(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert (await client.get("/api/v1/seasons")).status_code == 401
    await sign_in(client, monkeypatch)
    other_season_id = uuid.uuid4()
    other_goal_id = uuid.uuid4()
    async with db.async_session() as session:
        other = Account(
            auth_issuer="https://other.example",
            auth_subject="other",
            time_zone="UTC",
        )
        session.add(other)
        await session.flush()
        from koach.models import Goal

        session.add(
            HealthSeason(
                id=other_season_id,
                account_id=other.id,
                name="hidden",
                starts_on=date(2026, 1, 1),
                is_current=True,
            )
        )
        await session.flush()
        session.add(
            Goal(
                id=other_goal_id,
                account_id=other.id,
                season_id=other_season_id,
                description="hidden",
            )
        )
        await session.commit()

    assert (await client.get("/api/v1/seasons/current")).json() is None
    assert all(
        season["id"] != str(other_season_id)
        for season in (await client.get("/api/v1/seasons")).json()
    )
    assert (await client.get(f"/api/v1/seasons/{other_season_id}")).status_code == 404
    assert (
        await client.patch(
            f"/api/v1/seasons/{other_season_id}",
            json={"name": "stolen", "starts_on": "2026-01-01"},
        )
    ).status_code == 404
    assert (
        await client.post(
            "/api/v1/seasons",
            json={
                "account_id": str(other.id),
                "name": "injected",
                "starts_on": "2026-01-01",
            },
        )
    ).status_code == 422
    assert (
        await client.post(f"/api/v1/seasons/{other_season_id}/select-current")
    ).status_code == 404
    assert (
        await client.post(
            f"/api/v1/seasons/{other_season_id}/goals",
            json={"description": "stolen"},
        )
    ).status_code == 404
    assert (
        await client.patch(
            f"/api/v1/seasons/{other_season_id}/goals/{other_goal_id}",
            json={"description": "stolen"},
        )
    ).status_code == 404


@pytest.mark.anyio
async def test_current_switch_preserves_training_and_rolls_back_on_failure(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    await sign_in(client, monkeypatch)
    first = await create_season(client, name="first", starts_on="2026-01-01")
    second = await create_season(client, name="second", starts_on="2026-06-01")
    assert (
        await client.post(f"/api/v1/seasons/{first['id']}/select-current")
    ).status_code == 200

    async with db.async_session() as session:
        account = await session.scalar(select(Account))
        assert account is not None
        plan = PlannedWorkout(
            account_id=account.id,
            season_id=uuid.UUID(str(first["id"])),
            planned_on=date(2026, 7, 1),
            name="Ride",
            activity_type="ride",
            prescription={"schema_version": 1},
        )
        session.add(plan)
        await session.flush()
        training = TrainingSession(
            account_id=account.id,
            season_id=uuid.UUID(str(first["id"])),
            planned_workout_id=plan.id,
            performed_on=date(2026, 7, 2),
            name="Ride",
            activity_type="ride",
            performance={"schema_version": 1},
        )
        session.add(training)
        await session.commit()
        plan_id, training_id = plan.id, training.id

    edited = await client.patch(
        f"/api/v1/seasons/{first['id']}",
        json={
            "name": "first edited",
            "starts_on": "2025-12-01",
            "ends_on": "2026-12-31",
        },
    )
    assert edited.status_code == 200

    original_flush = db.async_session.class_.flush

    async def fail_target_flush(self, objects=None):
        if objects and any(
            isinstance(obj, HealthSeason) and obj.id == uuid.UUID(str(second["id"]))
            for obj in objects
        ):
            raise RuntimeError("synthetic switch failure")
        return await original_flush(self, objects)

    monkeypatch.setattr(db.async_session.class_, "flush", fail_target_flush)
    with pytest.raises(RuntimeError, match="synthetic switch failure"):
        async with db.async_session() as session:
            account = await session.scalar(select(Account))
            assert account is not None
            await SeasonService(session).select_current(
                account, uuid.UUID(str(second["id"]))
            )
    monkeypatch.setattr(db.async_session.class_, "flush", original_flush)

    current = (await client.get("/api/v1/seasons/current")).json()
    assert current["id"] == first["id"]
    assert (
        await client.post(f"/api/v1/seasons/{second['id']}/select-current")
    ).status_code == 200
    async with db.async_session() as session:
        saved_plan = await session.get(PlannedWorkout, plan_id)
        assert saved_plan is not None
        assert str(saved_plan.season_id) == first["id"]
        assert saved_plan.prescription == {"schema_version": 1}
        saved_training = await session.get(TrainingSession, training_id)
        assert saved_training is not None
        assert str(saved_training.season_id) == first["id"]


@pytest.mark.anyio
async def test_competing_current_switches_leave_exactly_one_current(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    await sign_in(client, monkeypatch)
    first = await create_season(client, name="first", starts_on="2026-01-01")
    second = await create_season(client, name="second", starts_on="2026-02-01")
    async with db.async_session() as session:
        account_id = await session.scalar(select(Account.id))
    assert account_id is not None

    async def switch(season_id: str) -> None:
        async with db.async_session() as session:
            account = await session.get(Account, account_id)
            assert account is not None
            await SeasonService(session).select_current(account, uuid.UUID(season_id))

    await asyncio.gather(switch(str(first["id"])), switch(str(second["id"])))
    async with db.async_session() as session:
        current = (
            await session.scalars(
                select(HealthSeason).where(
                    HealthSeason.account_id == account_id,
                    HealthSeason.is_current.is_(True),
                )
            )
        ).all()
    assert len(current) == 1


@pytest.mark.anyio
async def test_current_switch_waits_for_account_row_lock(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    await sign_in(client, monkeypatch)
    first = await create_season(client, name="first", starts_on="2026-01-01")
    second = await create_season(client, name="second", starts_on="2026-02-01")
    assert (
        await client.post(f"/api/v1/seasons/{first['id']}/select-current")
    ).status_code == 200
    async with db.async_session() as session:
        account_id = await session.scalar(select(Account.id))
    assert account_id is not None

    async with db.async_session() as blocker:
        locked = await blocker.scalar(
            select(Account).where(Account.id == account_id).with_for_update()
        )
        assert locked is not None

        async def switch() -> None:
            async with db.async_session() as session:
                account = await session.get(Account, account_id)
                assert account is not None
                await SeasonService(session).select_current(
                    account, uuid.UUID(str(second["id"]))
                )

        switch_task = asyncio.create_task(switch())
        done, _ = await asyncio.wait({switch_task}, timeout=0.2)
        assert not done, "switch bypassed the locked account row"
        await blocker.commit()
        await switch_task

    assert (await client.get("/api/v1/seasons/current")).json()["id"] == second["id"]
