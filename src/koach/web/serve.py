"""Static file serving for the frontend in production."""

from pathlib import Path

from fastapi import FastAPI
from starlette.exceptions import HTTPException
from starlette.responses import Response
from starlette.staticfiles import StaticFiles
from starlette.types import Scope

FRONTEND_DIST = Path(__file__).parent / "frontend" / "dist"
BACKEND_PREFIXES = frozenset({"api", "auth", "assets", "healthz", "readyz"})


class SPAStaticFiles(StaticFiles):
    """Serve the SPA shell for browser routes while preserving backend 404s."""

    async def get_response(self, path: str, scope: Scope) -> Response:
        try:
            return await super().get_response(path, scope)
        except HTTPException as exc:
            if exc.status_code != 404 or not _is_spa_navigation(path, scope):
                raise
            return await super().get_response("index.html", scope)


def _is_spa_navigation(path: str, scope: Scope) -> bool:
    if scope.get("method") not in ("GET", "HEAD"):
        return False
    if path.split("/", 1)[0] in BACKEND_PREFIXES:
        return False
    return "." not in path.rsplit("/", 1)[-1]


def mount_frontend(app: FastAPI) -> None:
    """Mount the frontend static files if the dist directory exists.

    In production, the frontend is built to `web/frontend/dist/` and served
    as static files. In development, the frontend dev server runs separately.
    """
    if FRONTEND_DIST.is_dir():
        app.mount(
            "/",
            SPAStaticFiles(directory=str(FRONTEND_DIST), html=True),
            name="frontend",
        )
