"""Request access: anyone signed out may leave an email, as in accanto.

The answer never says whether the address was already listed or allowlisted, so
the form cannot be used to learn who uses Koach. The email is never logged or
put on a span (constitution 8.2); only the operator's command prints the list.
"""

from collections.abc import Sequence
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from koach.errors import AppError
from koach.models.access_requests import AccessRequest


class TooManyAccessRequestsError(AppError):
    status_code = 429
    code = "too_many_requests"

    def __init__(self) -> None:
        super().__init__("Too many requests right now. Try again later.")


async def request_access(
    sessions: async_sessionmaker[AsyncSession], email: str, *, hourly_limit: int
) -> None:
    """Keep `email` once. Past `hourly_limit` new addresses an hour, refuse.

    The count is read without a lock, so a burst can pass the cap by the
    requests in flight; enough for a spam brake.
    """
    async with sessions.begin() as session:
        # A repeat stores nothing, so it is answered the same even at the cap.
        if await session.scalar(
            select(AccessRequest.id).where(AccessRequest.email == email)
        ):
            return
        recent = await session.scalar(
            select(func.count()).where(
                AccessRequest.created_at > func.now() - timedelta(hours=1)
            )
        )
        if (recent or 0) >= hourly_limit:
            raise TooManyAccessRequestsError()
        await session.execute(
            insert(AccessRequest)
            .values(email=email)
            .on_conflict_do_nothing(index_elements=["email"])
        )


async def list_requests(
    sessions: async_sessionmaker[AsyncSession],
) -> Sequence[tuple[str, datetime]]:
    async with sessions() as session:
        rows = await session.execute(
            select(AccessRequest.email, AccessRequest.created_at).order_by(
                AccessRequest.created_at
            )
        )
        return [(email, at) for email, at in rows]
