"""Isolated real-Postgres databases for integration tests."""

from __future__ import annotations

import asyncio
import os
import uuid
from contextlib import contextmanager
from typing import TYPE_CHECKING

import pytest
from alembic.config import Config
from sqlalchemy.engine import URL, make_url

from alembic import command
from koach.config import settings
from tests.postgres import create_database, database_name, drop_database, render_url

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
    asyncio.run(drop_database(base_database_url))
    try:
        asyncio.run(create_database(base_database_url))
        run_alembic(render_url(base_database_url), "head")
        yield
    finally:
        asyncio.run(drop_database(base_database_url))


@pytest.fixture
def isolated_database(
    base_database_url: URL, template_database: None
) -> Generator[str]:
    test_url = base_database_url.set(database=f"koach_test_{uuid.uuid4().hex}")
    try:
        asyncio.run(
            create_database(test_url, template=database_name(base_database_url))
        )
        yield render_url(test_url)
    finally:
        asyncio.run(drop_database(test_url))


def run_alembic(database_url: str, revision: str, *, downgrade: bool = False) -> None:
    with _alembic_config(database_url) as config:
        if downgrade:
            command.downgrade(config, revision)
        else:
            command.upgrade(config, revision)


def check_alembic(database_url: str) -> None:
    """Assert that registered SQLAlchemy metadata matches the migrated database."""
    with _alembic_config(database_url) as config:
        command.check(config)


@contextmanager
def _alembic_config(database_url: str) -> Generator[Config]:
    """Point Alembic at one isolated database for a single command."""
    previous_settings_url = settings.database_url
    settings.database_url = database_url
    try:
        yield Config("alembic.ini")
    finally:
        settings.database_url = previous_settings_url
