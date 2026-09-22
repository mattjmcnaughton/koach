from __future__ import annotations

import asyncio
import base64
import json
import os
import socket
import subprocess
import sys
import time
import uuid
from contextlib import asynccontextmanager, contextmanager
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryFile
from typing import TYPE_CHECKING

import httpx
import pytest
from itsdangerous import TimestampSigner
from sqlalchemy.engine import make_url

from koach.config import settings
from tests.integration.conftest import run_alembic
from tests.postgres import connect, create_database, drop_database, render_url

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Generator

ROOT = Path(__file__).parents[2]


@dataclass(frozen=True)
class RunningApp:
    origin: str
    pid: int
    startup_id: uuid.UUID
    process: subprocess.Popen[bytes]


def available_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


@contextmanager
def running_app(database_url: str) -> Generator[RunningApp]:
    port = available_port()
    origin = f"http://127.0.0.1:{port}"
    startup_id = uuid.uuid4()
    with TemporaryFile() as output:
        process = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "koach.app:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
                "--no-access-log",
            ],
            cwd=ROOT,
            env={
                **os.environ,
                "DATABASE_URL": database_url,
                "ENV": "test",
                "OIDC_CALLBACK_URL": f"{origin}/auth/callback",
                "KOACH_TEST_PROCESS_START_ID": str(startup_id),
            },
            stdout=output,
            stderr=subprocess.STDOUT,
        )
        try:
            wait_until_ready(process, origin, output)
            yield RunningApp(
                origin=origin,
                pid=process.pid,
                startup_id=startup_id,
                process=process,
            )
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=10)


def wait_until_ready(process: subprocess.Popen[bytes], origin: str, output) -> None:
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        if process.poll() is not None:
            output.seek(0)
            raise RuntimeError(output.read().decode(errors="replace"))
        try:
            if httpx.get(f"{origin}/readyz", timeout=0.5).status_code == 200:
                return
        except httpx.HTTPError:
            pass
        time.sleep(0.05)
    raise RuntimeError("FastAPI process did not become ready")


def signed_session(account_id: uuid.UUID) -> str:
    payload = base64.b64encode(json.dumps({"account_id": str(account_id)}).encode())
    return TimestampSigner(settings.session_secret_key).sign(payload).decode()


def owner_client(app: RunningApp, account_id: uuid.UUID) -> httpx.Client:
    return httpx.Client(
        base_url=app.origin,
        headers={"Origin": app.origin},
        cookies={"session": signed_session(account_id)},
        timeout=10,
    )


async def seed_owner(database_url: str, account_id: uuid.UUID) -> None:
    connection = await connect(database_url)
    try:
        await connection.execute(
            """
            INSERT INTO account (id, auth_issuer, auth_subject, time_zone)
            VALUES ($1, $2, $3, $4)
            """,
            account_id,
            settings.owner_oidc_issuer,
            settings.owner_oidc_subject,
            "America/Los_Angeles",
        )
    finally:
        await connection.close()


async def personal_row_counts(database_url: str) -> tuple[int, int, int, int]:
    connection = await connect(database_url)
    try:
        counts = []
        for table in (
            "health_season",
            "goal",
            "planned_workout",
            "training_session",
        ):
            counts.append(
                int(
                    await connection.fetchval(
                        f'SELECT count(*) FROM "{table}"'  # noqa: S608
                    )
                )
            )
        return counts[0], counts[1], counts[2], counts[3]
    finally:
        await connection.close()


@asynccontextmanager
async def fresh_database() -> AsyncGenerator[str]:
    fresh_url = make_url(settings.database_url).set(
        database=f"koach_restart_fresh_{uuid.uuid4().hex}"
    )
    await create_database(fresh_url)
    try:
        database_url = render_url(fresh_url)
        await asyncio.to_thread(run_alembic, database_url, "head")
        yield database_url
    finally:
        await drop_database(fresh_url)


async def database_exists(database_url: str) -> bool:
    url = make_url(database_url)
    connection = await connect(url.set(database="postgres"))
    try:
        return bool(
            await connection.fetchval(
                "SELECT EXISTS(SELECT 1 FROM pg_database WHERE datname = $1)",
                url.database,
            )
        )
    finally:
        await connection.close()


def create_saved_daily_loop(client: httpx.Client) -> dict[str, str]:
    season_response = client.post(
        "/api/v1/seasons",
        json={"name": "Restart proof", "starts_on": "2026-09-01"},
    )
    assert season_response.status_code == 201, season_response.text
    season = season_response.json()
    goal_response = client.post(
        f"/api/v1/seasons/{season['id']}/goals",
        json={
            "description": "Start cycling",
            "strategy": "Take short rides consistently.",
        },
    )
    assert goal_response.status_code == 201, goal_response.text
    assert (
        client.post(f"/api/v1/seasons/{season['id']}/select-current").status_code == 200
    )

    template_response = client.post(
        "/api/v1/templates",
        json={
            "name": "Strength A",
            "activity_type": "strength",
            "prescription": {
                "schema_version": 1,
                "exercises": [{"name": "Squat", "sets": [{"reps": 5}]}],
            },
        },
    )
    assert template_response.status_code == 201, template_response.text
    template = template_response.json()
    plan_response = client.post(
        "/api/v1/schedule/workouts",
        json={
            "season_id": season["id"],
            "planned_on": "2026-09-21",
            "template_id": template["id"],
        },
    )
    assert plan_response.status_code == 201, plan_response.text
    plan = plan_response.json()
    session_id = str(uuid.uuid4())
    recorded_response = client.post(
        f"/api/v1/schedule/workouts/{plan['id']}/record",
        json={
            "outcome": "partial",
            "session_id": session_id,
            "performed_on": "2026-09-22",
            "performance": {
                "schema_version": 1,
                "exercises": [{"name": "Squat", "sets": [{"reps": 4}]}],
            },
            "note": "Saved before restart.",
        },
    )
    assert recorded_response.status_code == 200, recorded_response.text
    return {
        "season_id": season["id"],
        "goal_id": goal_response.json()["id"],
        "template_id": template["id"],
        "plan_id": plan["id"],
        "session_id": session_id,
    }


def assert_saved_daily_loop(client: httpx.Client, identifiers: dict[str, str]) -> None:
    season = client.get(f"/api/v1/seasons/{identifiers['season_id']}")
    assert season.status_code == 200
    assert season.json()["goals"][0]["id"] == identifiers["goal_id"]

    template = client.get(f"/api/v1/templates/{identifiers['template_id']}")
    assert template.status_code == 200
    week = client.get("/api/v1/week?starts_on=2026-09-21")
    assert week.status_code == 200
    workout = week.json()["days"][0]["planned_workouts"][0]
    assert workout["id"] == identifiers["plan_id"]
    assert workout["outcome"] == "partial"
    assert workout["actual_session"]["id"] == identifiers["session_id"]
    assert workout["actual_session"]["note"] == "Saved before restart."

    history = client.get("/api/v1/history")
    assert history.status_code == 200
    assert history.json()["entries"][0]["workout"]["id"] == identifiers["plan_id"]


@pytest.mark.anyio
async def test_saved_daily_loop_survives_distinct_process_restart_and_fresh_db_does_not(
    isolated_database: str,
) -> None:
    account_id = uuid.uuid4()
    await seed_owner(isolated_database, account_id)

    with running_app(isolated_database) as first:
        with owner_client(first, account_id) as client:
            identifiers = create_saved_daily_loop(client)
        first_pid = first.pid
        first_startup_id = first.startup_id
        first_process = first.process
    assert first.process.poll() is not None

    with running_app(isolated_database) as second:
        assert first_process.poll() is not None
        assert second.process is not first_process
        assert second.startup_id != first_startup_id
        with owner_client(second, account_id) as client:
            assert_saved_daily_loop(client, identifiers)
    assert second.process.poll() is not None
    assert await personal_row_counts(isolated_database) == (1, 1, 1, 1)

    assert first_pid > 0 and second.pid > 0

    async with fresh_database() as fresh_database_url:
        assert await personal_row_counts(fresh_database_url) == (0, 0, 0, 0)
        with (
            running_app(fresh_database_url) as fresh,
            owner_client(fresh, account_id) as client,
        ):
            assert client.get("/api/v1/history").status_code == 401
        assert fresh.process.poll() is not None


@pytest.mark.anyio
async def test_owned_process_and_fresh_database_cleanup_survive_failures(
    isolated_database: str,
) -> None:
    class ExpectedError(Exception):
        pass

    process: subprocess.Popen[bytes] | None = None
    with pytest.raises(ExpectedError), running_app(isolated_database) as app:
        process = app.process
        raise ExpectedError
    assert process is not None and process.poll() is not None

    fresh_url: str | None = None
    with pytest.raises(ExpectedError):
        async with fresh_database() as owned_url:
            fresh_url = owned_url
            assert await database_exists(owned_url)
            raise ExpectedError
    assert fresh_url is not None
    assert not await database_exists(fresh_url)
