"""Shared PostgreSQL lifecycle support for isolated tests."""

from __future__ import annotations

import asyncpg
from sqlalchemy.engine import URL, make_url


async def connect(database_url: URL | str) -> asyncpg.Connection:
    url = database_url if isinstance(database_url, URL) else make_url(database_url)
    return await asyncpg.connect(
        user=url.username,
        password=url.password,
        database=url.database,
        host=url.query.get("host") or url.host,
        port=url.port,
    )


async def create_database(database_url: URL, *, template: str = "template0") -> None:
    connection = await connect(database_url.set(database="postgres"))
    try:
        await connection.execute(
            f'CREATE DATABASE "{database_name(database_url)}" TEMPLATE "{template}"'
        )
    finally:
        await connection.close()


async def drop_database(database_url: URL) -> None:
    connection = await connect(database_url.set(database="postgres"))
    try:
        await connection.execute(
            """
            SELECT pg_terminate_backend(pid)
            FROM pg_stat_activity
            WHERE datname = $1 AND pid <> pg_backend_pid()
            """,
            database_name(database_url),
        )
        await connection.execute(
            f'DROP DATABASE IF EXISTS "{database_name(database_url)}"'
        )
    finally:
        await connection.close()


def database_name(url: URL) -> str:
    if url.database is None:
        raise RuntimeError("database URL must include a database name")
    return url.database


def render_url(url: URL) -> str:
    return url.render_as_string(hide_password=False)
