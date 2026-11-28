"""Static file serving for the frontend in production."""

from pathlib import Path, PurePosixPath

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException
from starlette.types import Scope

FRONTEND_DIST = Path(__file__).parent / "frontend" / "dist"


class SPAStaticFiles(StaticFiles):
    """Serve index.html for client-side routes such as /today, so reloads work.

    API paths and file-like paths (with an extension) still return 404.
    """

    async def get_response(self, path: str, scope: Scope):
        try:
            return await super().get_response(path, scope)
        except HTTPException as exc:
            first = PurePosixPath(path).parts[:1]
            if (
                exc.status_code != 404
                or first == ("api",)
                or "." in PurePosixPath(path).name
            ):
                raise
            return await super().get_response("index.html", scope)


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
