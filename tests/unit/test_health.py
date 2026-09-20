"""Health probes distinguish a live process from a usable database."""

from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from koach.app import create_app


def test_liveness():
    with TestClient(create_app()) as client:
        response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.parametrize("database_available", [True, False])
def test_readiness(database_available):
    session = AsyncMock()
    if not database_available:
        session.execute.side_effect = ConnectionError("database unavailable")
    with patch("koach.db.async_session") as factory:
        factory.return_value.__aenter__.return_value = session
        with TestClient(create_app()) as client:
            response = client.get("/readyz")
    assert response.status_code == (200 if database_available else 503)
    assert response.json()["status"] == ("ready" if database_available else "not ready")
