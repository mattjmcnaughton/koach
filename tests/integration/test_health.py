"""/readyz reads the real schema revision as koach_app (TDD 4.6)."""

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker

from koach.app import create_app
from koach.routers.health import SCHEMA_REVISION

pytestmark = pytest.mark.anyio


async def _readyz(app_engine: AsyncEngine, monkeypatch) -> httpx.Response:
    monkeypatch.setattr("koach.db.async_session", async_sessionmaker(app_engine))
    transport = httpx.ASGITransport(app=create_app())
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        return await c.get("/readyz")


async def test_ready_on_a_migrated_database(app_engine, monkeypatch):
    response = await _readyz(app_engine, monkeypatch)
    assert response.status_code == 200, response.text
    assert response.json()["schema"] >= SCHEMA_REVISION


async def test_not_ready_when_the_schema_is_behind(
    app_engine, owner_engine, monkeypatch
):
    async with owner_engine.begin() as connection:
        await connection.execute(
            text("UPDATE alembic_version SET version_num = '0000'")
        )
    response = await _readyz(app_engine, monkeypatch)
    assert response.status_code == 503
    assert response.json()["database"] == "schema behind"
