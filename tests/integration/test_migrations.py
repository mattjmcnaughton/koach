"""Catalog-level checks for the initial domain migration."""

from __future__ import annotations

import asyncio

from tests.postgres import connect

from .conftest import check_alembic, run_alembic

DOMAIN_TABLES = {
    "account",
    "health_season",
    "goal",
    "workout_template",
    "planned_workout",
    "planned_rest_day",
    "training_session",
}


async def _tables(database_url: str) -> set[str]:
    connection = await connect(database_url)
    try:
        rows = await connection.fetch(
            "SELECT tablename FROM pg_tables WHERE schemaname = 'public'"
        )
        return {row["tablename"] for row in rows}
    finally:
        await connection.close()


async def _constraints(database_url: str) -> dict[str, tuple[str, str]]:
    connection = await connect(database_url)
    try:
        rows = await connection.fetch(
            """
            SELECT conname, contype::text, confdeltype::text
            FROM pg_constraint
            JOIN pg_namespace ON pg_namespace.oid = connamespace
            WHERE nspname = 'public'
            """
        )
        return {row["conname"]: (row["contype"], row["confdeltype"]) for row in rows}
    finally:
        await connection.close()


async def _indexes(database_url: str) -> dict[str, str]:
    connection = await connect(database_url)
    try:
        rows = await connection.fetch(
            """
            SELECT indexname, indexdef
            FROM pg_indexes
            WHERE schemaname = 'public'
            """
        )
        return {row["indexname"]: row["indexdef"] for row in rows}
    finally:
        await connection.close()


async def _account_count(database_url: str) -> int:
    connection = await connect(database_url)
    try:
        return await connection.fetchval("SELECT count(*) FROM account")
    finally:
        await connection.close()


def test_initial_migration_downgrades_reapplies_and_repeats(
    isolated_database: str,
) -> None:
    assert asyncio.run(_tables(isolated_database)) >= DOMAIN_TABLES
    assert asyncio.run(_account_count(isolated_database)) == 0

    run_alembic(isolated_database, "base", downgrade=True)
    assert DOMAIN_TABLES.isdisjoint(asyncio.run(_tables(isolated_database)))

    run_alembic(isolated_database, "head")
    run_alembic(isolated_database, "head")
    check_alembic(isolated_database)
    assert asyncio.run(_tables(isolated_database)) >= DOMAIN_TABLES
    assert asyncio.run(_account_count(isolated_database)) == 0


def test_initial_migration_creates_documented_constraints_and_indexes(
    isolated_database: str,
) -> None:
    constraints = asyncio.run(_constraints(isolated_database))
    indexes = asyncio.run(_indexes(isolated_database))

    assert {
        "uq_account_auth_identity",
        "uq_health_season_account_id_id",
        "ck_health_season_date_range",
        "uq_planned_workout_account_season_id",
        "uq_planned_rest_day_account_date",
        "uq_training_session_planned_workout",
        "fk_training_session_plan_owner_season",
    } <= constraints.keys()
    assert {
        "uq_health_season_current_account",
        "ix_planned_workout_account_date",
        "ix_training_session_account_date",
    } <= indexes.keys()
    assert "ix_planned_workout_account_season" not in indexes
    assert "WHERE (is_current = true)" in indexes["uq_health_season_current_account"]

    foreign_keys = [value for value in constraints.values() if value[0] == "f"]
    assert foreign_keys
    assert all(delete_action == "r" for _, delete_action in foreign_keys)
