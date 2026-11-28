"""Request access: with sign-in's start and callback, a route needing no sign-in."""

from typing import Annotated

from fastapi import APIRouter, Depends

from koach.config import settings
from koach.dependencies import Sessions, check_write
from koach.dtos.access_requests import AccessRequested, AccessRequestIn
from koach.services.access_requests import request_access

router = APIRouter(prefix="/api/access-requests", tags=["access requests"])


@router.post("", status_code=202)
async def create(
    body: AccessRequestIn,
    sessions: Sessions,
    _: Annotated[None, Depends(check_write)],
) -> AccessRequested:
    """Leave an email to ask for an invitation. The answer is always the same."""
    if not body.website:
        await request_access(
            sessions, body.email, hourly_limit=settings.access_requests_per_hour
        )
    return AccessRequested()
