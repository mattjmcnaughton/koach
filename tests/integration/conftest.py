"""Isolated real-Postgres databases for integration tests."""

from __future__ import annotations

import asyncio
import os
import uuid
from typing import TYPE_CHECKING

import asyncpg
import pytest
from alembic.config import Config
from sqlalchemy.engine import URL, make_url

from alembic import command
from koach.config import settings

if TYPE_CHECKING:
    from collections.abc import Generator

TEMPLATE_PREFIX = "koach_test_base"
RUN_ID = uuid.uuid4().hex[:12]


@pytest.fixture(scope="session")
def worker_id() -> str:
    return os.environ.get("PYTEST_XDIST_WORKER", "gw0")


@pytest.fixture(scope="session")
def base_database_url(worker_id: str) -> URL:
    return make_url(settings.database_url).set(
        database=f"{TEMPLATE_PREFIX}_{RUN_ID}_{worker_id}"
    )


@pytest.fixture(scope="session")
def template_database(base_database_url: URL) -> Generator[None]:
    asyncio.run(_drop_database(base_database_url))
    try:
        asyncio.run(_create_database(base_database_url))
        run_alembic(render_url(base_database_url), "head")
        yield
    finally:
        asyncio.run(_drop_database(base_database_url))


@pytest.fixture
def isolated_database(
    base_database_url: URL, template_database: None
) -> Generator[str]:
    test_url = base_database_url.set(database=f"koach_test_{uuid.uuid4().hex}")
    try:
        asyncio.run(
            _create_database(test_url, template=_database_name(base_database_url))
        )
        yield render_url(test_url)
    finally:
        asyncio.run(_drop_database(test_url))


async def connect(database_url: URL | str) -> asyncpg.Connection:
    url = database_url if isinstance(database_url, URL) else make_url(database_url)
    return await asyncpg.connect(
        user=url.username,
        password=url.password,
        database=url.database,
        host=url.query.get("host") or url.host,
        port=url.port,
    )


async def _admin_connection(database_url: URL) -> asyncpg.Connection:
    return await connect(database_url.set(database="postgres"))


async def _create_database(database_url: URL, *, template: str = "template0") -> None:
    connection = await _admin_connection(database_url)
    try:
        await connection.execute(
            f'CREATE DATABASE "{_database_name(database_url)}" TEMPLATE "{template}"'
        )
    finally:
        await connection.close()


async def _drop_database(database_url: URL) -> None:
    connection = await _admin_connection(database_url)
    try:
        await connection.execute(
            """
            SELECT pg_terminate_backend(pid)
            FROM pg_stat_activity
            WHERE datname = $1 AND pid <> pg_backend_pid()
            """,
            _database_name(database_url),
        )
        await connection.execute(
            f'DROP DATABASE IF EXISTS "{_database_name(database_url)}"'
        )
    finally:
        await connection.close()


def run_alembic(database_url: str, revision: str, *, downgrade: bool = False) -> None:
    previous_env_url = os.environ.get("DATABASE_URL")
    previous_settings_url = settings.database_url
    os.environ["DATABASE_URL"] = database_url
    settings.database_url = database_url
    try:
        config = Config("alembic.ini")
        if downgrade:
            command.downgrade(config, revision)
        else:
            command.upgrade(config, revision)
    finally:
        settings.database_url = previous_settings_url
        if previous_env_url is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = previous_env_url


def check_alembic(database_url: str) -> None:
    """Assert that registered SQLAlchemy metadata matches the migrated database."""
    previous_env_url = os.environ.get("DATABASE_URL")
    previous_settings_url = settings.database_url
    os.environ["DATABASE_URL"] = database_url
    settings.database_url = database_url
    try:
        command.check(Config("alembic.ini"))
    finally:
        settings.database_url = previous_settings_url
        if previous_env_url is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = previous_env_url


def _database_name(url: URL) -> str:
    if url.database is None:
        raise RuntimeError("database URL must include a database name")
    return url.database


def render_url(url: URL) -> str:
    return url.render_as_string(hide_password=False)
