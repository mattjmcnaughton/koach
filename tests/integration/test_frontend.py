"""Build the frontend first: these checks exercise the production app mount."""

import re

from fastapi.testclient import TestClient

from koach.app import create_app
from koach.web.serve import FRONTEND_DIST


def test_built_frontend_and_api_share_the_app():
    assert (FRONTEND_DIST / "index.html").is_file(), "Run just build-fe first"
    with TestClient(create_app()) as client:
        page = client.get("/")
        assert page.status_code == 200
        assert '<div id="root">' in page.text
        assets = re.findall(r'(?:src|href)="(/assets/[^\"]+)"', page.text)
        assert assets
        for asset in assets:
            assert client.get(asset).status_code == 200
        assert client.get("/healthz").json() == {"status": "ok"}
        assert client.get("/api/missing").status_code == 404
        for route in ("/login", "/account"):
            deep_link = client.get(route)
            assert deep_link.status_code == 200
            assert '<div id="root">' in deep_link.text
        for route in ("/api/v1/missing", "/auth/missing", "/assets/missing"):
            assert client.get(route).status_code == 404
        assert client.post("/account").status_code != 200
