"""Off days (T42, TDD R2 5.2, PLAN-1, PLAN-8 to PLAN-10).

Revision ID: 0019
Revises: 0018
Create Date: 2026-11-29

Provisional number: the merge queue sets the final one at landing.

Additive only: one new table, which the release still running between migrate
and deploy neither reads nor writes.

`off_days` holds one live row per User and date (U14): setting a date that is
already off finds it, and clearing it soft-deletes the row, so setting the date
again later inserts a new one. Setting an off day and planning on its date take
the same advisory lock first (D26), since no constraint spans the two tables.

Grants: `koach_app` keeps SELECT and INSERT, loses DELETE and TRUNCATE, and may
UPDATE only `deleted_at`, which clearing sets.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op
from koach.migrations import create_user_table

revision: str = "0019"
down_revision: str | Sequence[str] | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create `off_days` with its one-per-date index and restricted grants."""
    create_user_table(
        "off_days",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("on_date", sa.Date(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index(
        "uq_off_days_date",
        "off_days",
        ["user_id", "on_date"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.execute("REVOKE UPDATE, DELETE, TRUNCATE ON off_days FROM koach_app")
    op.execute("GRANT UPDATE (deleted_at) ON off_days TO koach_app")


def downgrade() -> None:
    """Migrations are forward-only (constitution 6.5)."""
    raise NotImplementedError("Koach migrations are forward-only")
