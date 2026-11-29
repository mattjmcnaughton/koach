"""Entries and measurements (T11, ADR 0006, TDD 5.3).

Revision ID: 0005
Revises: 0004
Create Date: 2026-11-29

Additive only: the release still running between migrate and deploy reads and
writes neither table, and no existing table or function changes.

`entries` is the class table's parent: kind, local date and time, and the
source the service sets from the credential (constitution 1.4). Its `kind`
check lists the R1 kinds; meals, drinks and training sessions add their own
child tables in their tickets. `measurements` is the first child, keyed by the
entry's ID. It repeats the entry's User and date through a composite foreign key
that follows the entry on update, so the database keeps an entry and its values
with one owner, and "one day total per kind per date" (LOG-5, U14) is a partial
unique index. Steps are whole and sleep at most 24 hours. `estimated` names the
columns holding estimates (D10), limited by a `CHECK` to `value`.

Both are User data, made with `create_user_table`, so Delete all my data's
cascade removes them.

Grants: new tables get `koach_app`'s default SELECT, INSERT, UPDATE, DELETE.
Entries are soft-deleted, never deleted or truncated, so `koach_app` loses
DELETE and TRUNCATE on both. An entry's kind and source are fixed once
recorded, so it may update only the date, time and `deleted_at` on `entries`,
and only the value, its marks and `deleted_at` on `measurements`. A
measurement's own date follows its entry through the foreign key, whose
cascade runs as the table owner.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op
from koach.migrations import create_user_table

revision: str = "0005"
down_revision: str | Sequence[str] | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create entries and measurements, with koach_app's grants."""
    create_user_table(
        "entries",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("local_date", sa.Date(), nullable=False),
        sa.Column("local_time", sa.Time(), nullable=True),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("agent_id", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    # The target of each child table's (id, user_id, local_date) foreign key.
    op.create_unique_constraint(
        "uq_entries_id_user_id_local_date", "entries", ["id", "user_id", "local_date"]
    )
    op.create_check_constraint(
        "entries_kind",
        "entries",
        "kind IN ('training_session', 'meal', 'drink', 'measurement')",
    )
    op.create_check_constraint(
        "entries_source", "entries", "source IN ('person', 'agent', 'device')"
    )
    op.create_check_constraint(
        "entries_agent_id", "entries", "(source = 'agent') = (agent_id IS NOT NULL)"
    )
    op.create_index(
        "ix_entries_user_id_local_date", "entries", ["user_id", "local_date"]
    )

    create_user_table(
        "measurements",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("local_date", sa.Date(), nullable=False),
        sa.Column("value", sa.Numeric(), nullable=True),
        sa.Column(
            "estimated",
            postgresql.ARRAY(sa.Text()),
            nullable=False,
            server_default="{}",
        ),
    )
    op.create_foreign_key(
        "measurements_entry",
        "measurements",
        "entries",
        ["id", "user_id", "local_date"],
        ["id", "user_id", "local_date"],
        ondelete="CASCADE",
        onupdate="CASCADE",
    )
    op.create_check_constraint(
        "measurements_kind", "measurements", "kind IN ('steps', 'sleep', 'body_weight')"
    )
    op.create_check_constraint(
        "measurements_estimated", "measurements", "estimated <@ ARRAY['value']::text[]"
    )
    op.create_check_constraint("measurements_value", "measurements", "value >= 0")
    op.create_check_constraint(
        "measurements_whole_steps",
        "measurements",
        "kind <> 'steps' OR value = trunc(value)",
    )
    op.create_check_constraint(
        "measurements_sleep_hours", "measurements", "kind <> 'sleep' OR value <= 24"
    )
    # One live day total per kind per date (LOG-5, U14); body weight has none.
    op.create_index(
        "uq_measurements_day_total",
        "measurements",
        ["user_id", "kind", "local_date"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL AND kind IN ('steps', 'sleep')"),
    )

    op.execute("REVOKE UPDATE, DELETE, TRUNCATE ON entries FROM koach_app")
    op.execute(
        "GRANT UPDATE (local_date, local_time, deleted_at) ON entries TO koach_app"
    )
    op.execute("REVOKE UPDATE, DELETE, TRUNCATE ON measurements FROM koach_app")
    op.execute(
        "GRANT UPDATE (value, estimated, deleted_at) ON measurements TO koach_app"
    )


def downgrade() -> None:
    """Migrations are forward-only (constitution 6.5)."""
    raise NotImplementedError("Koach migrations are forward-only")
