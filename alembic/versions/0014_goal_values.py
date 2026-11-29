"""Goal values (T18, TDD 5.2, SEA-2e).

Revision ID: 0014
Revises: 0012
Create Date: 2026-11-29

Additive only: the release still running between migrate and deploy reads and
writes no goal values, and no existing table, function or grant changes.

`goal_values` is User data, made with `create_user_table`, so it is audited and
Delete all my data's cascade removes it. Each value names its goal through a
composite `(goal_id, user_id)` foreign key, so a value and its goal have one
owner.

Rules the database holds (constitution 3.4, U14):
- one live value per goal and date: a partial unique index, so recording on
  a date that has one replaces it and two at once cannot both stay;
- a value's source is a person, an agent or a device, and only an agent's
  names its agent.

Grants: the new table gets `koach_app`'s default SELECT, INSERT, UPDATE,
DELETE. A value is soft-deleted, never removed, and keeps its goal and who
recorded it, so `koach_app` loses DELETE and TRUNCATE and may update only its
date, its number, `updated_at` and `deleted_at`.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op
from koach.migrations import create_user_table

revision: str = "0014"
down_revision: str | Sequence[str] | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create goal_values, its rules and koach_app's grants."""
    create_user_table(
        "goal_values",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("goal_id", sa.Uuid(), nullable=False),
        sa.Column("on_date", sa.Date(), nullable=False),
        sa.Column("value", sa.Numeric(), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("agent_id", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_foreign_key(
        "goal_values_goal",
        "goal_values",
        "goals",
        ["goal_id", "user_id"],
        ["id", "user_id"],
        ondelete="CASCADE",
    )
    op.create_check_constraint(
        "goal_values_source", "goal_values", "source IN ('person', 'agent', 'device')"
    )
    op.create_check_constraint(
        "goal_values_agent_id",
        "goal_values",
        "(source = 'agent') = (agent_id IS NOT NULL)",
    )
    # One live value per goal and date (SEA-2e, U14); it also serves reading
    # every goal's values at once.
    op.create_index(
        "uq_goal_values_on_date",
        "goal_values",
        ["goal_id", "on_date"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    op.execute("REVOKE UPDATE, DELETE, TRUNCATE ON goal_values FROM koach_app")
    op.execute(
        "GRANT UPDATE (on_date, value, updated_at, deleted_at) ON goal_values "
        "TO koach_app"
    )


def downgrade() -> None:
    """Migrations are forward-only (constitution 6.5)."""
    raise NotImplementedError("Koach migrations are forward-only")
