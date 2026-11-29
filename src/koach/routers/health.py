"""Health check endpoints."""

from fastapi import APIRouter
from fastapi.responses import JSONResponse

router = APIRouter(tags=["health"])

# The oldest schema this code works with. Bump it in the same change as code that
# needs a newer migration. Migrations are hand-numbered and forward-only, and each
# one works with the release still running, so a newer schema is fine: the check is
# "at or past", which also keeps /readyz green between a migration and its deploy.
# 0024 is provisional: the merge queue renumbers it with its migration.
SCHEMA_REVISION = "0024"


def _at_least(revision: str | None, required: str) -> bool:
    return bool(revision and revision.isdigit()) and int(revision) >= int(required)


@router.get("/healthz")
async def healthz() -> dict:
    """Liveness probe."""
    return {"status": "ok"}


@router.get("/readyz", response_model=None)
async def readyz() -> dict | JSONResponse:
    """Readiness probe: the database answers and its schema is new enough."""
    from sqlalchemy import text

    from koach.db import async_session

    try:
        async with async_session() as session:
            result = await session.execute(
                text("SELECT max(version_num) FROM alembic_version")
            )
            revision = result.scalar_one_or_none()
    except Exception:
        return JSONResponse(
            {"status": "not ready", "database": "unreachable"}, status_code=503
        )
    if not _at_least(revision, SCHEMA_REVISION):
        return JSONResponse(
            {
                "status": "not ready",
                "database": "schema behind",
                "schema": revision,
                "required": SCHEMA_REVISION,
            },
            status_code=503,
        )
    return {"status": "ready", "schema": revision}
