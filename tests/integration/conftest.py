"""Postgres 16 fixtures: a fresh database per test, cloned from a migrated template.

`TEST_DATABASE_URL` names a superuser on the server (default: the
docker-compose Postgres). The template is migrated as that user, who stands in
for `koach_owner`, with `koach_app`'s default privileges set as in production
(docs/technical/box-operations.md). Tests then write as `koach_app`.
"""

import asyncio
import os
from collections.abc import AsyncIterator
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
import sqlalchemy as sa
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from alembic import command, op
from koach.migrations import create_user_table
from koach.services import weather

ADMIN_URL = make_url(
    os.environ.get(
        "TEST_DATABASE_URL",
        "postgresql+asyncpg://postgres:postgres@localhost:5432/postgres",
    )
)
TEMPLATE = "koach_template"
ROOT = Path(__file__).resolve().parents[2]


def _url(database: str) -> URL:
    return ADMIN_URL.set(database=database)


def _migrate(connection: sa.Connection) -> None:
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "alembic"))
    config.attributes["connection"] = connection
    command.upgrade(config, "head")
    # The test migration: a User-data table made with the helper, with a
    # partial unique index like one day total per date (U14).
    with Operations.context(MigrationContext.configure(connection)):
        create_user_table(
            "test_day_totals",
            sa.Column("id", sa.Uuid(), primary_key=True),
            sa.Column("day", sa.Date(), nullable=False),
            sa.Column("value", sa.Numeric(), nullable=True),
        )
        op.create_index(
            "uq_test_day_totals_day",
            "test_day_totals",
            ["user_id", "day"],
            unique=True,
            postgresql_where=sa.text("deleted_at IS NULL"),
        )


async def _build_template() -> None:
    admin = create_async_engine(_url("postgres"), isolation_level="AUTOCOMMIT")
    async with admin.connect() as connection:
        if not await connection.scalar(
            text("SELECT 1 FROM pg_roles WHERE rolname = 'koach_app'")
        ):
            await connection.execute(
                text("CREATE ROLE koach_app NOSUPERUSER NOCREATEDB NOCREATEROLE")
            )
        await connection.execute(text(f"DROP DATABASE IF EXISTS {TEMPLATE} (FORCE)"))
        await connection.execute(text(f"CREATE DATABASE {TEMPLATE}"))
    await admin.dispose()

    template = create_async_engine(_url(TEMPLATE))
    async with template.begin() as connection:
        await connection.execute(text("REVOKE CREATE ON SCHEMA public FROM PUBLIC"))
        await connection.execute(
            text(
                "ALTER DEFAULT PRIVILEGES IN SCHEMA public "
                "GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO koach_app"
            )
        )
        await connection.execute(
            text(
                "ALTER DEFAULT PRIVILEGES IN SCHEMA public "
                "GRANT USAGE, SELECT ON SEQUENCES TO koach_app"
            )
        )
        await connection.run_sync(_migrate)
    await template.dispose()


@pytest.fixture(scope="session")
def migrated_template() -> str:
    asyncio.run(_build_template())
    return TEMPLATE


@pytest.fixture
async def database(migrated_template: str) -> AsyncIterator[str]:
    name = f"koach_test_{uuid4().hex}"
    admin = create_async_engine(_url("postgres"), isolation_level="AUTOCOMMIT")
    async with admin.connect() as connection:
        await connection.execute(
            text(f"CREATE DATABASE {name} TEMPLATE {migrated_template}")
        )
    try:
        yield name
    finally:
        async with admin.connect() as connection:
            await connection.execute(text(f"DROP DATABASE {name} (FORCE)"))
        await admin.dispose()


@pytest.fixture
async def owner_engine(database: str) -> AsyncIterator[AsyncEngine]:
    """The migrating owner, for setup and for reading what koach_app cannot."""
    engine = create_async_engine(_url(database))
    yield engine
    await engine.dispose()


@pytest.fixture
async def app_engine(database: str) -> AsyncIterator[AsyncEngine]:
    """Connections whose current role is `koach_app`, with only its grants."""
    engine = create_async_engine(
        _url(database), connect_args={"server_settings": {"role": "koach_app"}}
    )
    yield engine
    await engine.dispose()


@pytest.fixture(autouse=True)
def _no_real_weather(monkeypatch):
    """No test reaches Open-Meteo by accident; one that needs weather installs
    `test_weather.FakeOpenMeteo` over this (constitution 5.6)."""

    def refuse(request: httpx.Request) -> httpx.Response:
        raise AssertionError(
            f"a test called the real weather provider: {request.url.host}"
        )

    monkeypatch.setattr(
        weather, "provider", weather.OpenMeteo(httpx.MockTransport(refuse))
    )


async def suggestions_settled(attempts: int = 500) -> None:
    """Poll until no suggestion run is starting or running (TDD R2 7).

    A strength session with sets starts one in the background; a test that
    counts queries, or sends the next Turn, waits for it first. Never a fixed
    sleep.
    """
    from koach.services import suggestion_runs

    for _ in range(attempts):
        if suggestion_runs.idle():
            return
        await asyncio.sleep(0.01)
    raise AssertionError("timed out waiting for suggestion runs to end")
