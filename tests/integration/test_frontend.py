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


def test_client_routes_reload_to_the_app_but_missing_files_do_not():
    with TestClient(create_app()) as client:
        for path in ["/today", "/week/", "/season/some-id"]:
            page = client.get(path)
            assert page.status_code == 200, path
            assert '<div id="root">' in page.text
        for path in ["/api/missing", "/api", "/assets/missing.js", "/icons/x.png"]:
            response = client.get(path)
            assert response.status_code == 404, path
            assert response.json()["error"]["code"] == "not_found"
        assert client.post("/today").status_code == 405
