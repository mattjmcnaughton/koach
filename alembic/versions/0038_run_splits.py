"""Run splits: a session's time over each mile, in order.

Revision ID: 0038
Revises: 0037
Create Date: 2026-12-03

Expand only: a new table that the release still running between migrate and
deploy neither reads nor writes.

- `run_splits`: one row per split of a training session, in `position`
  order, each with its time and distance, both known and above zero. Each
  split keeps its own distance, so a mile split is 1609.344 m, the 0.2 mi
  left over at the end is shorter, and splits of another length (800 m)
  need no change here. Splits are not recorded sets: personal records, best
  times and the plan's per-set comparison never read them.
- It cascades with its session, and with the User through `user_id`, so
  Delete all my data removes it. Splits are replaced whole, never edited in
  place: koach_app may set only `deleted_at`, as on `recorded_sets`.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op
from koach.migrations import create_user_table

revision: str = "0038"
down_revision: str | Sequence[str] | None = "0037"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create `run_splits` with its checks, index and grants."""
    create_user_table(
        "run_splits",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("duration_seconds", sa.Integer(), nullable=False),
        sa.Column("distance_m", sa.Numeric(), nullable=False),
    )
    op.create_foreign_key(
        "run_splits_session",
        "run_splits",
        "training_sessions",
        ["session_id", "user_id"],
        ["id", "user_id"],
        ondelete="CASCADE",
    )
    op.create_check_constraint(
        "run_splits_duration", "run_splits", "duration_seconds > 0"
    )
    op.create_check_constraint("run_splits_distance", "run_splits", "distance_m > 0")
    op.create_index(
        "uq_run_splits_position",
        "run_splits",
        ["session_id", "position"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.execute("REVOKE UPDATE, DELETE, TRUNCATE ON run_splits FROM koach_app")
    op.execute("GRANT UPDATE (deleted_at) ON run_splits TO koach_app")


def downgrade() -> None:
    """Migrations are forward-only (constitution 6.5)."""
    raise NotImplementedError("Koach migrations are forward-only")
