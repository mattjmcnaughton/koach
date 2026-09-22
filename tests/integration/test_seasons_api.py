from __future__ import annotations

import asyncio
import uuid
from datetime import date
from typing import TYPE_CHECKING

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from koach import db
from koach.app import create_app
from koach.auth import AuthIdentity
from koach.config import settings
from koach.models import Account, Goal, HealthSeason, PlannedWorkout, TrainingSession
from koach.repositories.seasons import SeasonRepository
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
        transport=ASGITransport(app=season_app),
        base_url="http://test",
        headers={
            "Origin": settings.oidc_callback_url.removesuffix("/auth/callback")
        },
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
    assert season["name"] == "2026 Q3"
    assert season["ends_on"] == "2026-09-30"
    first_goal = await client.post(
        f"/api/v1/seasons/{season['id']}/goals",
        json={
            "description": "\u2003Cut out alcohol\u3000",
            "strategy": "  Make an alcohol-free drink the default.  ",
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
    assert first_goal.json()["description"] == "Cut out alcohol"
    assert first_goal.json()["strategy"] == "Make an alcohol-free drink the default."

    detail = (await client.get(f"/api/v1/seasons/{season['id']}")).json()
    assert {
        "name": detail["name"],
        "starts_on": detail["starts_on"],
        "ends_on": detail["ends_on"],
    } == {
        "name": "2026 Q3",
        "starts_on": "2026-07-01",
        "ends_on": "2026-09-30",
    }
    assert [(goal["description"], goal["strategy"]) for goal in detail["goals"]] == [
        ("Cut out alcohol", "Make an alcohol-free drink the default."),
        ("Start cycling", "Build consistency through short rides."),
    ]
    assert set(detail["goals"][0]) == {
        "id",
        "season_id",
        "description",
        "strategy",
    }

    first_goal_id = first_goal.json()["id"]
    goal_id = second_goal.json()["id"]
    edited = await client.patch(
        f"/api/v1/seasons/{season['id']}/goals/{goal_id}",
        json={"description": "Start cycling outdoors", "strategy": "  "},
    )
    assert edited.status_code == 200
    assert edited.json()["id"] == goal_id
    assert edited.json()["strategy"] is None
    failed_goal_edit = await client.patch(
        f"/api/v1/seasons/{season['id']}/goals/{goal_id}",
        json={"description": "x" * 501},
    )
    assert failed_goal_edit.status_code == 422

    edited_season = await client.patch(
        f"/api/v1/seasons/{season['id']}",
        json={
            "name": "2026 summer",
            "starts_on": "2026-07-01",
            "ends_on": None,
        },
    )
    assert edited_season.status_code == 200
    assert edited_season.json()["id"] == season["id"]
    failed_season_edit = await client.patch(
        f"/api/v1/seasons/{season['id']}",
        json={
            "name": "should not persist",
            "starts_on": "2026-09-01",
            "ends_on": "2026-08-31",
        },
    )
    assert failed_season_edit.status_code == 422

    fresh_detail = (await client.get(f"/api/v1/seasons/{season['id']}")).json()
    assert {
        "id": fresh_detail["id"],
        "name": fresh_detail["name"],
        "starts_on": fresh_detail["starts_on"],
        "ends_on": fresh_detail["ends_on"],
    } == {
        "id": season["id"],
        "name": "2026 summer",
        "starts_on": "2026-07-01",
        "ends_on": None,
    }
    assert [
        (goal["id"], goal["description"], goal["strategy"])
        for goal in fresh_detail["goals"]
    ] == [
        (
            first_goal_id,
            "Cut out alcohol",
            "Make an alcohol-free drink the default.",
        ),
        (goal_id, "Start cycling outdoors", None),
    ]

    async with db.async_session() as session:
        account_id = await session.scalar(select(Account.id))
        assert account_id is not None
        plan = PlannedWorkout(
            account_id=account_id,
            season_id=uuid.UUID(str(season["id"])),
            planned_on=date(2026, 7, 1),
            name="Ride",
            activity_type="ride",
            prescription={"duration_minutes": 30},
        )
        session.add(plan)
        await session.flush()
        training = TrainingSession(
            account_id=account_id,
            season_id=uuid.UUID(str(season["id"])),
            planned_workout_id=plan.id,
            performed_on=date(2026, 7, 2),
            name="Ride",
            activity_type="ride",
            performance={"duration_minutes": 24},
        )
        session.add(training)
        await session.commit()
        original_plan_id, original_training_id = plan.id, training.id

    another = await create_season(
        client,
        name="2026 overlap",
        starts_on="2026-06-15",
        ends_on="2026-07-15",
    )
    another_detail = (await client.get(f"/api/v1/seasons/{another['id']}")).json()
    assert another_detail["ends_on"] == "2026-07-15"
    assert another_detail["goals"] == []

    async with db.async_session() as session:
        assert await session.scalar(select(func.count()).select_from(HealthSeason)) == 2
        assert await session.scalar(select(func.count()).select_from(Goal)) == 2
        assert (
            await session.scalar(select(func.count()).select_from(PlannedWorkout)) == 1
        )
        assert (
            await session.scalar(select(func.count()).select_from(TrainingSession)) == 1
        )
        saved_plan = await session.get(PlannedWorkout, original_plan_id)
        saved_training = await session.get(TrainingSession, original_training_id)
        assert saved_plan is not None and saved_training is not None
        assert str(saved_plan.season_id) == season["id"]
        assert str(saved_training.season_id) == season["id"]
        assert saved_plan.prescription == {"duration_minutes": 30}
        assert saved_training.performance == {"duration_minutes": 24}


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("method", "path", "payload"),
    [
        ("GET", "/api/v1/seasons", None),
        ("GET", "/api/v1/seasons/current", None),
        ("GET", f"/api/v1/seasons/{uuid.uuid4()}", None),
        (
            "POST",
            "/api/v1/seasons",
            {"name": "blocked", "starts_on": "2026-01-01"},
        ),
        (
            "PATCH",
            f"/api/v1/seasons/{uuid.uuid4()}",
            {"name": "blocked", "starts_on": "2026-01-01"},
        ),
        ("POST", f"/api/v1/seasons/{uuid.uuid4()}/select-current", None),
        (
            "POST",
            f"/api/v1/seasons/{uuid.uuid4()}/goals",
            {"description": "blocked"},
        ),
        (
            "PATCH",
            f"/api/v1/seasons/{uuid.uuid4()}/goals/{uuid.uuid4()}",
            {"description": "blocked"},
        ),
    ],
)
async def test_every_season_route_requires_authentication(
    client: AsyncClient,
    method: str,
    path: str,
    payload: dict[str, str] | None,
) -> None:
    kwargs = {"json": payload} if payload is not None else {}
    assert (await client.request(method, path, **kwargs)).status_code == 401


@pytest.mark.anyio
async def test_authentication_and_owner_scoping_return_404(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    await sign_in(client, monkeypatch)
    owner_season = await create_season(client, name="visible", starts_on="2026-01-01")
    owner_goal_response = await client.post(
        f"/api/v1/seasons/{owner_season['id']}/goals",
        json={"description": "visible"},
    )
    assert owner_goal_response.status_code == 201
    owner_goal_id = owner_goal_response.json()["id"]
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
        other_account_id = other.id

    assert (await client.get("/api/v1/seasons/current")).json() is None
    assert [
        season["id"] for season in (await client.get("/api/v1/seasons")).json()
    ] == [owner_season["id"]]
    assert (await client.get(f"/api/v1/seasons/{other_season_id}")).status_code == 404
    assert (
        await client.patch(
            f"/api/v1/seasons/{other_season_id}",
            json={"name": "stolen", "starts_on": "2026-01-01"},
        )
    ).status_code == 404
    forged = await client.post(
        "/api/v1/seasons",
        json={
            "account_id": str(other_account_id),
            "name": "injected",
            "starts_on": "2026-01-01",
        },
    )
    assert forged.status_code == 422
    created = await create_season(client, name="owned", starts_on="2026-02-01")
    async with db.async_session() as session:
        saved_created = await session.get(HealthSeason, uuid.UUID(str(created["id"])))
        assert saved_created is not None
        assert saved_created.account_id != other_account_id
        assert (
            await session.scalar(
                select(func.count())
                .select_from(HealthSeason)
                .where(HealthSeason.account_id == other_account_id)
            )
            == 1
        )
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
    assert (
        await client.patch(
            f"/api/v1/seasons/{owner_season['id']}/goals/{other_goal_id}",
            json={"description": "stolen"},
        )
    ).status_code == 404
    assert (
        await client.patch(
            f"/api/v1/seasons/{other_season_id}/goals/{owner_goal_id}",
            json={"description": "stolen"},
        )
    ).status_code == 404

    owner_detail = (await client.get(f"/api/v1/seasons/{owner_season['id']}")).json()
    assert owner_detail["goals"] == [
        {
            "id": owner_goal_id,
            "season_id": owner_season["id"],
            "description": "visible",
            "strategy": None,
        }
    ]


@pytest.mark.anyio
async def test_current_switch_preserves_training_and_rolls_back_on_failure(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    await sign_in(client, monkeypatch)
    first = await create_season(client, name="first", starts_on="2026-01-01")
    second = await create_season(client, name="second", starts_on="2026-06-01")
    prior_goal = await client.post(
        f"/api/v1/seasons/{first['id']}/goals",
        json={"description": "Keep riding", "strategy": "Easy weekday rides"},
    )
    assert prior_goal.status_code == 201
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
            performance={"schema_version": 1, "duration_minutes": 25},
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
    cleared_previous = False

    async def fail_target_flush(self, objects=None):
        nonlocal cleared_previous
        if objects and any(
            isinstance(obj, HealthSeason)
            and obj.id == uuid.UUID(str(first["id"]))
            and not obj.is_current
            for obj in objects
        ):
            cleared_previous = True
        if objects and any(
            isinstance(obj, HealthSeason) and obj.id == uuid.UUID(str(second["id"]))
            for obj in objects
        ):
            assert cleared_previous, (
                "target flushed before the previous current cleared"
            )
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
    assert cleared_previous

    current = (await client.get("/api/v1/seasons/current")).json()
    assert current["id"] == first["id"]
    assert (
        await client.post(f"/api/v1/seasons/{second['id']}/select-current")
    ).status_code == 200
    fresh_current = (await client.get("/api/v1/seasons/current")).json()
    assert fresh_current["id"] == second["id"]
    listed = (await client.get("/api/v1/seasons")).json()
    assert [(season["id"], season["is_current"]) for season in listed] == [
        (second["id"], True),
        (first["id"], False),
    ]
    prior_detail = (await client.get(f"/api/v1/seasons/{first['id']}")).json()
    assert prior_detail["name"] == "first edited"
    assert prior_detail["goals"] == [
        {
            "id": prior_goal.json()["id"],
            "season_id": first["id"],
            "description": "Keep riding",
            "strategy": "Easy weekday rides",
        }
    ]
    async with db.async_session() as session:
        saved_plan = await session.get(PlannedWorkout, plan_id)
        assert saved_plan is not None
        assert str(saved_plan.season_id) == first["id"]
        assert saved_plan.prescription == {"schema_version": 1}
        saved_training = await session.get(TrainingSession, training_id)
        assert saved_training is not None
        assert str(saved_training.season_id) == first["id"]
        assert saved_training.performance == {
            "schema_version": 1,
            "duration_minutes": 25,
        }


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
    attempted_lock = asyncio.Event()
    original_lock = SeasonRepository.lock_account

    async def observed_lock(self, locked_account_id):
        attempted_lock.set()
        return await original_lock(self, locked_account_id)

    monkeypatch.setattr(SeasonRepository, "lock_account", observed_lock)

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
        await asyncio.wait_for(attempted_lock.wait(), timeout=1)
        with pytest.raises(TimeoutError):
            await asyncio.wait_for(asyncio.shield(switch_task), timeout=0.2)
        await blocker.commit()
        await switch_task

    assert (await client.get("/api/v1/seasons/current")).json()["id"] == second["id"]
