"""Health probes distinguish a live process from a usable database."""

import re
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from koach.app import create_app
from koach.routers.health import SCHEMA_REVISION

VERSIONS = Path(__file__).resolve().parents[2] / "alembic" / "versions"


def test_liveness():
    with TestClient(create_app()) as client:
        response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def _readyz(revision=None, error=None):
    session = AsyncMock()
    if error:
        session.execute.side_effect = error
    else:
        session.execute.return_value = MagicMock(
            scalar_one_or_none=MagicMock(return_value=revision)
        )
    with patch("koach.db.async_session") as factory:
        factory.return_value.__aenter__.return_value = session
        with TestClient(create_app()) as client:
            return client.get("/readyz")


def _next(revision: str, step: int) -> str:
    return f"{int(revision) + step:0{len(revision)}d}"


def test_ready_when_the_schema_is_the_required_revision():
    response = _readyz(SCHEMA_REVISION)
    assert response.status_code == 200
    assert response.json() == {"status": "ready", "schema": SCHEMA_REVISION}


def test_ready_when_the_schema_is_newer():
    # Between a migration and its deploy, the old code runs on the newer schema.
    newer = _next(SCHEMA_REVISION, 10)
    assert _readyz(newer).status_code == 200


@pytest.mark.parametrize("revision", [None, "", "0000", "abc"])
def test_not_ready_when_the_schema_is_missing_or_behind(revision):
    older = revision if revision != "0000" else _next(SCHEMA_REVISION, -1)
    response = _readyz(older)
    assert response.status_code == 503
    assert response.json()["database"] == "schema behind"
    assert response.json()["required"] == SCHEMA_REVISION


def test_not_ready_when_the_database_is_unreachable():
    response = _readyz(error=ConnectionError("database unavailable"))
    assert response.status_code == 503
    assert response.json() == {"status": "not ready", "database": "unreachable"}


def test_the_required_revision_is_a_migration_that_exists():
    revisions = {
        m.group(1)
        for f in VERSIONS.glob("*.py")
        if (m := re.search(r'^revision: str = "(\w+)"', f.read_text(), re.M))
    }
    assert SCHEMA_REVISION in revisions
