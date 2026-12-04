"""Weekly off days (T42): weekdays that are off days, and dates that aren't.

Revision ID: 0039
Revises: 0038
Create Date: 2026-12-04

Expand only. The release still running between migrate and deploy neither
reads nor writes `weekly_off_days`, and reads every `off_days` row as an off
day, which all of them are until the new release writes an ordinary one.

- `weekly_off_days`: a rule naming the weekdays (1 = Monday) that are off days
  from `starts_on` until a later rule replaces it, so earlier dates keep the
  rule that applied then. One live rule per User and start date; changing it
  again the same day soft-deletes that day's and inserts another. koach_app
  may set only `deleted_at`, as on `off_days`.
- `off_days.off`: true for every existing row. False marks a date the weekly
  rule would make off as an ordinary date (training on a Sunday anyway). It is
  set on insert only, so the grants on `off_days` stay as they are.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op
from koach.migrations import create_user_table

revision: str = "0039"
down_revision: str | Sequence[str] | None = "0038"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add `off_days.off`, and create `weekly_off_days` with its index and grants."""
    op.add_column(
        "off_days",
        sa.Column("off", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    create_user_table(
        "weekly_off_days",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("starts_on", sa.Date(), nullable=False),
        sa.Column("weekdays", sa.ARRAY(sa.Integer()), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_check_constraint(
        "weekly_off_days_weekdays",
        "weekly_off_days",
        "weekdays <@ ARRAY[1, 2, 3, 4, 5, 6, 7]",
    )
    op.create_index(
        "uq_weekly_off_days_starts_on",
        "weekly_off_days",
        ["user_id", "starts_on"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.execute("REVOKE UPDATE, DELETE, TRUNCATE ON weekly_off_days FROM koach_app")
    op.execute("GRANT UPDATE (deleted_at) ON weekly_off_days TO koach_app")


def downgrade() -> None:
    """Migrations are forward-only (constitution 6.5)."""
    raise NotImplementedError("Koach migrations are forward-only")
