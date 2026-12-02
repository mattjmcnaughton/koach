"""Every User-data table has its User foreign key, `deleted_at` and audit trigger.

A model table with `user_id` is User data (ADR 0005). Its trigger comes from
`koach.migrations.create_user_table`, so the table must be created with it in a
migration under `alembic/versions/`.
"""

import re
from pathlib import Path

import sqlalchemy as sa

import koach.models  # noqa: F401
from koach.db import Base

VERSIONS = Path(__file__).resolve().parents[2] / "alembic" / "versions"

# Tables with a `user_id` that are not User data, each with why.
NOT_USER_DATA = {
    # Sign-in state like sign_in_starts: who answered a connect request, not
    # their data; it cascades with the User (R3 TDD 5.1).
    "oauth_requests",
    # A browser's Web Push subscription: its endpoint and keys are capabilities
    # never copied into the audit log, and it moves to whoever registers it
    # again (T79). It cascades with the User.
    "push_devices",
    # The once-a-day claim of a reminder, not anything the User recorded (T79).
    "reminder_sends",
}


def _problems(metadata: sa.MetaData, migrations: str) -> list[str]:
    problems = []
    for table in metadata.tables.values():
        if "user_id" not in table.c or table.name in NOT_USER_DATA:
            continue
        if "deleted_at" not in table.c or not table.c.deleted_at.nullable:
            problems.append(f"{table.name}: no nullable deleted_at")
        if not any(
            fk.column.table.name == "users" and fk.ondelete == "CASCADE"
            for fk in table.c.user_id.foreign_keys
        ):
            problems.append(f"{table.name}: user_id is not users.id ON DELETE CASCADE")
        if not re.search(
            rf"create_user_table\(\s*[\"']{re.escape(table.name)}[\"']", migrations
        ):
            problems.append(f"{table.name}: not created with create_user_table")
    return problems


def _migrations() -> str:
    return "\n".join(path.read_text() for path in sorted(VERSIONS.glob("*.py")))


def test_every_user_data_table_has_its_trigger_deleted_at_and_user_key():
    assert _problems(Base.metadata, _migrations()) == []


def _metadata(*columns: sa.Column) -> sa.MetaData:
    metadata = sa.MetaData()
    sa.Table("users", metadata, sa.Column("id", sa.Uuid(), primary_key=True))
    sa.Table(
        "notes",
        metadata,
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE")),
        *columns,
    )
    return metadata


def _deleted_at() -> sa.Column:
    return sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True)


HELPER = 'create_user_table(\n    "notes",'


def test_a_table_made_with_the_helper_passes():
    assert _problems(_metadata(_deleted_at()), HELPER) == []


def test_fails_without_the_trigger():
    assert _problems(_metadata(_deleted_at()), 'op.create_table("notes")') == [
        "notes: not created with create_user_table"
    ]


def test_fails_without_deleted_at():
    assert _problems(_metadata(), HELPER) == ["notes: no nullable deleted_at"]


def test_fails_without_the_cascading_user_key():
    metadata = sa.MetaData()
    sa.Table("users", metadata, sa.Column("id", sa.Uuid(), primary_key=True))
    sa.Table(
        "notes",
        metadata,
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id")),
        _deleted_at(),
    )
    assert _problems(metadata, HELPER) == [
        "notes: user_id is not users.id ON DELETE CASCADE"
    ]
