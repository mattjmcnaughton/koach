"""Every failure is the one envelope, with the request's ID (U19)."""

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel

from koach.app import create_app
from koach.errors import NotFoundError
from koach.repositories.base import ConflictError


class Draft(BaseModel):
    title: str
    note: str


def _app():
    app = create_app()

    @app.post("/probe")
    async def probe(draft: Draft) -> Draft:
        return draft

    @app.get("/probe/{item_id}")
    async def someone_elses(item_id: str) -> dict:
        raise NotFoundError()

    @app.post("/probe/{item_id}")
    async def repeated_with_other_values(item_id: str) -> dict:
        raise ConflictError("synthetic-secret in a conflict")

    @app.get("/boom")
    async def boom() -> dict:
        raise RuntimeError("synthetic-secret in a traceback")

    return app


@pytest.fixture
def client(monkeypatch, tmp_path):
    # A built frontend mounts at "/" and would shadow the routes added above.
    monkeypatch.setattr("koach.web.serve.FRONTEND_DIST", tmp_path / "no-dist")
    with TestClient(_app(), raise_server_exceptions=False) as client:
        yield client


def _assert_envelope(response, status, code):
    assert response.status_code == status
    body = response.json()
    assert set(body) == {"error"}
    assert set(body["error"]) == {"code", "message", "details"}
    assert body["error"]["code"] == code
    assert body["error"]["message"]
    assert response.headers["X-Request-ID"]
    return body["error"]


@pytest.mark.parametrize(
    ("method", "path", "status", "code"),
    [
        ("GET", "/no/such/path", 404, "not_found"),
        ("DELETE", "/healthz", 405, "method_not_allowed"),
        # Another User's identifier reads exactly like one that does not exist.
        ("GET", "/probe/0b6f1c9e-synthetic", 404, "not_found"),
        ("POST", "/probe/0b6f1c9e-synthetic", 409, "conflict"),
        ("GET", "/boom", 500, "internal_error"),
    ],
)
def test_failures_use_the_envelope(client, method, path, status, code):
    error = _assert_envelope(client.request(method, path), status, code)
    assert error["details"] == []


def test_unexpected_error_hides_its_cause(client):
    for response in (client.get("/boom"), client.post("/probe/x")):
        assert "synthetic-secret" not in response.text


def test_validation_error_names_the_field_but_not_the_input(client):
    response = client.post("/probe", json={"title": 7, "note": "synthetic-secret"})
    error = _assert_envelope(response, 422, "validation_failed")
    assert error["details"] == [
        {"field": "body.title", "problem": "Input should be a valid string"}
    ]
    assert "synthetic-secret" not in response.text


def test_request_id_is_kept_when_plain_and_replaced_otherwise(client):
    assert client.get("/healthz", headers={"X-Request-ID": "abc-123"}).headers[
        "X-Request-ID"
    ] == ("abc-123")
    replaced = client.get("/no/such/path", headers={"X-Request-ID": "not plain!"})
    assert replaced.headers["X-Request-ID"] not in ("", "not plain!")


def test_each_request_gets_its_own_id(client):
    ids = {client.get("/healthz").headers["X-Request-ID"] for _ in range(3)}
    assert len(ids) == 3
