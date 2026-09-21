"""Behavioral PostgreSQL checks for domain constraints."""

from __future__ import annotations

import asyncio
import json
import uuid
from datetime import date

import asyncpg
import pytest

from .conftest import connect

EMPTY_STRENGTH = json.dumps({"schema_version": 1, "exercises": []})


async def _seed_accounts_and_seasons(
    database_url: str,
) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID, uuid.UUID, uuid.UUID]:
    connection = await connect(database_url)
    account_a, account_b = uuid.uuid4(), uuid.uuid4()
    season_a, season_a2, season_b = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    try:
        await connection.executemany(
            """
            INSERT INTO account (id, auth_issuer, auth_subject, time_zone)
            VALUES ($1, $2, $3, $4)
            """,
            [
                (account_a, "https://issuer.example", "owner-a", "America/New_York"),
                (account_b, "https://issuer.example", "owner-b", "Europe/London"),
            ],
        )
        await connection.executemany(
            """
            INSERT INTO health_season
                (id, account_id, name, starts_on, is_current)
            VALUES ($1, $2, $3, $4, false)
            """,
            [
                (season_a, account_a, "Season A", date(2026, 1, 1)),
                (season_a2, account_a, "Season A2", date(2026, 2, 1)),
                (season_b, account_b, "Season B", date(2026, 1, 1)),
            ],
        )
    finally:
        await connection.close()
    return account_a, account_b, season_a, season_a2, season_b


def test_ownership_scoped_foreign_keys_reject_cross_account_and_season_links(
    isolated_database: str,
) -> None:
    async def exercise() -> None:
        (
            account_a,
            account_b,
            season_a,
            season_a2,
            season_b,
        ) = await _seed_accounts_and_seasons(isolated_database)
        connection = await connect(isolated_database)
        plan_id = uuid.uuid4()
        template_b = uuid.uuid4()
        try:
            with pytest.raises(asyncpg.ForeignKeyViolationError):
                await connection.execute(
                    """
                    INSERT INTO goal
                        (id, account_id, season_id, description)
                    VALUES ($1, $2, $3, 'Cross-account goal')
                    """,
                    uuid.uuid4(),
                    account_a,
                    season_b,
                )

            await connection.execute(
                """
                INSERT INTO workout_template
                    (id, account_id, name, activity_type, prescription)
                VALUES ($1, $2, 'Account B template', 'strength', $3::jsonb)
                """,
                template_b,
                account_b,
                EMPTY_STRENGTH,
            )
            with pytest.raises(asyncpg.ForeignKeyViolationError):
                await connection.execute(
                    """
                    INSERT INTO planned_workout
                        (id, account_id, season_id, template_id, planned_on,
                         name, activity_type, prescription)
                    VALUES ($1, $2, $3, $4, $5, 'Cross-owner template',
                            'strength', $6::jsonb)
                    """,
                    uuid.uuid4(),
                    account_a,
                    season_a,
                    template_b,
                    date(2026, 1, 4),
                    EMPTY_STRENGTH,
                )

            with pytest.raises(asyncpg.ForeignKeyViolationError):
                await connection.execute(
                    """
                    INSERT INTO planned_rest_day
                        (id, account_id, season_id, planned_on)
                    VALUES ($1, $2, $3, $4)
                    """,
                    uuid.uuid4(),
                    account_a,
                    season_b,
                    date(2026, 1, 4),
                )

            with pytest.raises(asyncpg.ForeignKeyViolationError):
                await connection.execute(
                    """
                    INSERT INTO training_session
                        (id, account_id, season_id, performed_on,
                         name, activity_type, performance)
                    VALUES ($1, $2, $3, $4, 'Cross-owner unplanned',
                            'walk', $5::jsonb)
                    """,
                    uuid.uuid4(),
                    account_a,
                    season_b,
                    date(2026, 1, 4),
                    json.dumps({"schema_version": 1}),
                )

            await connection.execute(
                """
                INSERT INTO planned_workout
                    (id, account_id, season_id, planned_on, name,
                     activity_type, prescription)
                VALUES ($1, $2, $3, $4, 'Strength A', 'strength', $5::jsonb)
                """,
                plan_id,
                account_a,
                season_a,
                date(2026, 1, 5),
                EMPTY_STRENGTH,
            )
            with pytest.raises(asyncpg.ForeignKeyViolationError):
                await connection.execute(
                    """
                    INSERT INTO training_session
                        (id, account_id, season_id, planned_workout_id,
                         performed_on, name, activity_type, performance)
                    VALUES ($1, $2, $3, $4, $5, 'Wrong season',
                            'strength', $6::jsonb)
                    """,
                    uuid.uuid4(),
                    account_a,
                    season_a2,
                    plan_id,
                    date(2026, 1, 5),
                    EMPTY_STRENGTH,
                )
            with pytest.raises(asyncpg.ForeignKeyViolationError):
                await connection.execute(
                    """
                    INSERT INTO training_session
                        (id, account_id, season_id, planned_workout_id,
                         performed_on, name, activity_type, performance)
                    VALUES ($1, $2, $3, $4, $5, 'Wrong owner',
                            'strength', $6::jsonb)
                    """,
                    uuid.uuid4(),
                    account_b,
                    season_b,
                    plan_id,
                    date(2026, 1, 5),
                    EMPTY_STRENGTH,
                )
        finally:
            await connection.close()

    asyncio.run(exercise())


def test_unique_current_season_and_plan_session_link_are_enforced(
    isolated_database: str,
) -> None:
    async def exercise() -> None:
        account, _, season, season_2, _ = await _seed_accounts_and_seasons(
            isolated_database
        )
        connection = await connect(isolated_database)
        plan_id = uuid.uuid4()
        try:
            await connection.execute(
                "UPDATE health_season SET is_current = true WHERE id = $1", season
            )
            with pytest.raises(asyncpg.UniqueViolationError):
                await connection.execute(
                    "UPDATE health_season SET is_current = true WHERE id = $1",
                    season_2,
                )

            await connection.execute(
                """
                INSERT INTO planned_workout
                    (id, account_id, season_id, planned_on, name,
                     activity_type, prescription)
                VALUES ($1, $2, $3, $4, 'Ride', 'ride', $5::jsonb)
                """,
                plan_id,
                account,
                season,
                date(2026, 1, 5),
                json.dumps({"schema_version": 1}),
            )
            for number in range(2):
                statement = connection.execute(
                    """
                    INSERT INTO training_session
                        (id, account_id, season_id, planned_workout_id,
                         performed_on, name, activity_type, performance)
                    VALUES ($1, $2, $3, $4, $5, $6, 'ride', $7::jsonb)
                    """,
                    uuid.uuid4(),
                    account,
                    season,
                    plan_id,
                    date(2026, 1, 5),
                    f"Ride {number}",
                    json.dumps({"schema_version": 1}),
                )
                if number == 0:
                    await statement
                else:
                    with pytest.raises(asyncpg.UniqueViolationError):
                        await statement
        finally:
            await connection.close()

    asyncio.run(exercise())


def test_dates_text_and_checked_values_are_enforced(isolated_database: str) -> None:
    async def exercise() -> None:
        account, _, season, _, _ = await _seed_accounts_and_seasons(isolated_database)
        connection = await connect(isolated_database)
        try:
            invalid_statements = [
                (
                    """
                    INSERT INTO health_season
                        (id, account_id, name, starts_on, ends_on)
                    VALUES ($1, $2, 'Backwards', $3, $4)
                    """,
                    uuid.uuid4(),
                    account,
                    date(2026, 2, 1),
                    date(2026, 1, 31),
                ),
                (
                    """
                    INSERT INTO goal (id, account_id, season_id, description)
                    VALUES ($1, $2, $3, '   ')
                    """,
                    uuid.uuid4(),
                    account,
                    season,
                ),
                (
                    """
                    INSERT INTO planned_workout
                        (id, account_id, season_id, planned_on, name,
                         activity_type, prescription)
                    VALUES ($1, $2, $3, $4, 'Invalid', 'swim', $5::jsonb)
                    """,
                    uuid.uuid4(),
                    account,
                    season,
                    date(2026, 1, 5),
                    EMPTY_STRENGTH,
                ),
                (
                    """
                    INSERT INTO planned_workout
                        (id, account_id, season_id, planned_on, name,
                         activity_type, prescription, outcome)
                    VALUES ($1, $2, $3, $4, 'Invalid', 'strength',
                            $5::jsonb, 'maybe')
                    """,
                    uuid.uuid4(),
                    account,
                    season,
                    date(2026, 1, 5),
                    EMPTY_STRENGTH,
                ),
            ]
            for statement in invalid_statements:
                with pytest.raises(asyncpg.CheckViolationError):
                    await connection.execute(statement[0], *statement[1:])
        finally:
            await connection.close()

    asyncio.run(exercise())


@pytest.mark.parametrize(
    ("field", "whitespace"),
    [
        ("account.auth_issuer", "\t"),
        ("account.auth_subject", "\n"),
        ("account.time_zone", "\N{NO-BREAK SPACE}"),
        ("health_season.name", "\t\n"),
        ("goal.description", "\N{NO-BREAK SPACE}"),
        ("goal.strategy", "\t"),
        ("workout_template.name", "\n"),
        ("planned_workout.name", "\N{NO-BREAK SPACE}"),
        ("planned_workout.outcome_note", "\t\n"),
        ("training_session.name", "\n"),
        ("training_session.note", "\N{NO-BREAK SPACE}"),
    ],
)
def test_text_checks_reject_all_supported_whitespace(
    isolated_database: str, field: str, whitespace: str
) -> None:
    async def exercise() -> None:
        account, _, season, _, _ = await _seed_accounts_and_seasons(isolated_database)
        connection = await connect(isolated_database)
        try:
            statements: dict[str, tuple[str, tuple[object, ...]]] = {
                "account.auth_issuer": (
                    """
                    INSERT INTO account
                        (id, auth_issuer, auth_subject, time_zone)
                    VALUES ($1, $2, 'subject', 'UTC')
                    """,
                    (uuid.uuid4(), whitespace),
                ),
                "account.auth_subject": (
                    """
                    INSERT INTO account
                        (id, auth_issuer, auth_subject, time_zone)
                    VALUES ($1, 'https://other.example', $2, 'UTC')
                    """,
                    (uuid.uuid4(), whitespace),
                ),
                "account.time_zone": (
                    """
                    INSERT INTO account
                        (id, auth_issuer, auth_subject, time_zone)
                    VALUES ($1, 'https://other.example', 'subject', $2)
                    """,
                    (uuid.uuid4(), whitespace),
                ),
                "health_season.name": (
                    """
                    INSERT INTO health_season
                        (id, account_id, name, starts_on)
                    VALUES ($1, $2, $3, $4)
                    """,
                    (uuid.uuid4(), account, whitespace, date(2026, 3, 1)),
                ),
                "goal.description": (
                    """
                    INSERT INTO goal
                        (id, account_id, season_id, description)
                    VALUES ($1, $2, $3, $4)
                    """,
                    (uuid.uuid4(), account, season, whitespace),
                ),
                "goal.strategy": (
                    """
                    INSERT INTO goal
                        (id, account_id, season_id, description, strategy)
                    VALUES ($1, $2, $3, 'Goal', $4)
                    """,
                    (uuid.uuid4(), account, season, whitespace),
                ),
                "workout_template.name": (
                    """
                    INSERT INTO workout_template
                        (id, account_id, name, activity_type, prescription)
                    VALUES ($1, $2, $3, 'strength', $4::jsonb)
                    """,
                    (uuid.uuid4(), account, whitespace, EMPTY_STRENGTH),
                ),
                "planned_workout.name": (
                    """
                    INSERT INTO planned_workout
                        (id, account_id, season_id, planned_on, name,
                         activity_type, prescription)
                    VALUES ($1, $2, $3, $4, $5, 'strength', $6::jsonb)
                    """,
                    (
                        uuid.uuid4(),
                        account,
                        season,
                        date(2026, 1, 5),
                        whitespace,
                        EMPTY_STRENGTH,
                    ),
                ),
                "planned_workout.outcome_note": (
                    """
                    INSERT INTO planned_workout
                        (id, account_id, season_id, planned_on, name,
                         activity_type, prescription, outcome_note)
                    VALUES ($1, $2, $3, $4, 'Strength', 'strength',
                            $5::jsonb, $6)
                    """,
                    (
                        uuid.uuid4(),
                        account,
                        season,
                        date(2026, 1, 5),
                        EMPTY_STRENGTH,
                        whitespace,
                    ),
                ),
                "training_session.name": (
                    """
                    INSERT INTO training_session
                        (id, account_id, season_id, performed_on, name,
                         activity_type, performance)
                    VALUES ($1, $2, $3, $4, $5, 'strength', $6::jsonb)
                    """,
                    (
                        uuid.uuid4(),
                        account,
                        season,
                        date(2026, 1, 5),
                        whitespace,
                        EMPTY_STRENGTH,
                    ),
                ),
                "training_session.note": (
                    """
                    INSERT INTO training_session
                        (id, account_id, season_id, performed_on, name,
                         activity_type, performance, note)
                    VALUES ($1, $2, $3, $4, 'Strength', 'strength',
                            $5::jsonb, $6)
                    """,
                    (
                        uuid.uuid4(),
                        account,
                        season,
                        date(2026, 1, 5),
                        EMPTY_STRENGTH,
                        whitespace,
                    ),
                ),
            }
            statement, arguments = statements[field]
            with pytest.raises(asyncpg.CheckViolationError):
                await connection.execute(statement, *arguments)
        finally:
            await connection.close()

    asyncio.run(exercise())


def test_valid_history_shapes_persist_without_invented_measurements(
    isolated_database: str,
) -> None:
    async def exercise() -> None:
        account, _, season, _, _ = await _seed_accounts_and_seasons(isolated_database)
        connection = await connect(isolated_database)
        template_id = uuid.uuid4()
        first_plan, second_plan = uuid.uuid4(), uuid.uuid4()
        try:
            await connection.execute(
                """
                INSERT INTO goal
                    (id, account_id, season_id, description, strategy)
                VALUES ($1, $2, $3, 'Start cycling', 'Short accessible rides')
                """,
                uuid.uuid4(),
                account,
                season,
            )
            await connection.execute(
                """
                INSERT INTO workout_template
                    (id, account_id, name, activity_type, prescription)
                VALUES ($1, $2, 'Strength A', 'strength', $3::jsonb)
                """,
                template_id,
                account,
                EMPTY_STRENGTH,
            )
            await connection.executemany(
                """
                INSERT INTO planned_workout
                    (id, account_id, season_id, template_id, planned_on,
                     name, activity_type, prescription)
                VALUES ($1, $2, $3, $4, $5, $6, 'strength', $7::jsonb)
                """,
                [
                    (
                        first_plan,
                        account,
                        season,
                        template_id,
                        date(2026, 1, 5),
                        "Morning lift",
                        EMPTY_STRENGTH,
                    ),
                    (
                        second_plan,
                        account,
                        season,
                        template_id,
                        date(2026, 1, 5),
                        "Evening lift",
                        EMPTY_STRENGTH,
                    ),
                ],
            )
            await connection.execute(
                """
                INSERT INTO planned_rest_day
                    (id, account_id, season_id, planned_on)
                VALUES ($1, $2, $3, $4)
                """,
                uuid.uuid4(),
                account,
                season,
                date(2026, 1, 6),
            )
            await connection.executemany(
                """
                INSERT INTO training_session
                    (id, account_id, season_id, planned_workout_id,
                     performed_on, name, activity_type, performance)
                VALUES ($1, $2, $3, $4, $5, $6, $7, $8::jsonb)
                """,
                [
                    (
                        uuid.uuid4(),
                        account,
                        season,
                        first_plan,
                        date(2026, 1, 7),
                        "Morning lift",
                        "strength",
                        EMPTY_STRENGTH,
                    ),
                    (
                        uuid.uuid4(),
                        account,
                        season,
                        None,
                        date(2026, 1, 7),
                        "Walk",
                        "walk",
                        json.dumps({"schema_version": 1}),
                    ),
                ],
            )

            rows = await connection.fetch(
                "SELECT performance FROM training_session ORDER BY name"
            )
            assert len(rows) == 2
            assert json.loads(rows[0]["performance"]) == {
                "schema_version": 1,
                "exercises": [],
            }
            assert json.loads(rows[1]["performance"]) == {"schema_version": 1}
        finally:
            await connection.close()

    asyncio.run(exercise())


def test_referenced_seasons_and_templates_delete_restrictively(
    isolated_database: str,
) -> None:
    async def exercise() -> None:
        account, _, season, _, _ = await _seed_accounts_and_seasons(isolated_database)
        connection = await connect(isolated_database)
        template_id = uuid.uuid4()
        try:
            await connection.execute(
                """
                INSERT INTO workout_template
                    (id, account_id, name, activity_type, prescription)
                VALUES ($1, $2, 'Strength A', 'strength', $3::jsonb)
                """,
                template_id,
                account,
                EMPTY_STRENGTH,
            )
            await connection.execute(
                """
                INSERT INTO planned_workout
                    (id, account_id, season_id, template_id, planned_on,
                     name, activity_type, prescription)
                VALUES ($1, $2, $3, $4, $5, 'Strength A', 'strength', $6::jsonb)
                """,
                uuid.uuid4(),
                account,
                season,
                template_id,
                date(2026, 1, 5),
                EMPTY_STRENGTH,
            )
            with pytest.raises(asyncpg.ForeignKeyViolationError):
                await connection.execute(
                    "DELETE FROM workout_template WHERE id = $1", template_id
                )
            with pytest.raises(asyncpg.ForeignKeyViolationError):
                await connection.execute(
                    "DELETE FROM health_season WHERE id = $1", season
                )
        finally:
            await connection.close()

    asyncio.run(exercise())
