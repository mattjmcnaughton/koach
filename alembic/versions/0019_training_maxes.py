"""Training maxes (T47, TRN-7, TRN-7a, TDD R2 5.4).

Revision ID: 0019
Revises: 0018
Create Date: 2026-11-29

Provisional number: the merge queue sets the final one at landing.

Additive only: one new table that the release still running between migrate
and deploy neither reads nor writes. `set_targets.load_kind = 'percent'`
needs no schema change: T14's `CHECK`s already allow it (a percentage above 0
and at most 100, with no `load_kg`), and the service starts accepting it.

A training max is the person's own number for an exercise from a date, in kg
exactly (U9), never an estimate, so it has no `estimated` column
(constitution 1.6). An exercise has at most one live training max per date;
a later date's never changes how an earlier date reads (1.7). Its ID is
derived from the exercise and the date, so setting a date again updates the
row, and setting it after it was cleared brings that row back.

Grants: `koach_app` keeps SELECT and INSERT, loses DELETE and TRUNCATE, and
may UPDATE only `load_kg` and `deleted_at`.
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
    """Create `training_maxes`, its rules and koach_app's grants."""
    create_user_table(
        "training_maxes",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("exercise_id", sa.Uuid(), nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("load_kg", sa.Numeric(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_foreign_key(
        "training_maxes_exercise",
        "training_maxes",
        "exercises",
        ["exercise_id", "user_id"],
        ["id", "user_id"],
        ondelete="CASCADE",
    )
    op.create_check_constraint("training_maxes_load", "training_maxes", "load_kg > 0")
    op.create_index(
        "uq_training_maxes_from",
        "training_maxes",
        ["exercise_id", "effective_from"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.execute("REVOKE UPDATE, DELETE, TRUNCATE ON training_maxes FROM koach_app")
    op.execute("GRANT UPDATE (load_kg, deleted_at) ON training_maxes TO koach_app")


def downgrade() -> None:
    """Migrations are forward-only (constitution 6.5)."""
    raise NotImplementedError("Koach migrations are forward-only")
