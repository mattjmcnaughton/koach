"""Database engine and session configuration."""

from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from koach.config import settings


class Base(DeclarativeBase):
    """Base for application models registered with Alembic."""


# Neon closes idle connections, so check each pooled one before reuse.
engine = create_async_engine(
    settings.database_url, pool_pre_ping=True, hide_parameters=True
)
async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def get_session() -> AsyncGenerator[AsyncSession, None]:
    """Yield a database session (use as a FastAPI dependency)."""
    async with async_session() as session:
        yield session
