"""Suggestion runs, and a Turn's kind and hidden (T51, TDD R2 7, ADR 0010).

Revision ID: 0029
Revises: 0028
Create Date: 2026-11-29

Provisional number: the merge queue renumbers it if another migration lands
first. Additive only: the release still running between migrate and deploy
reads and writes no suggestion run, and inserts Turns without `kind` or
`hidden`, which take their defaults (`reply`, false).

- `turns.kind`: `reply` for every Turn so far, `suggestion` for one the server
  starts on its own (AGT-18). `turns.hidden`: a suggestion Turn that offered
  nothing, saved but not shown (PRD 11). koach_app may also update `hidden`.
- `suggestion_runs`: each run with its status. A partial unique index allows
  one progression run per training session, so a retried trigger, or the same
  session saved twice, inserts one (constitution 3.4). koach_app may update
  only what a run's progress sets, and never deletes one.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op
from koach.migrations import create_user_table

revision: str = "0029"
down_revision: str | Sequence[str] | None = "0028"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the Turn columns, `suggestion_runs`, their rules and grants."""
    op.add_column(
        "turns",
        sa.Column("kind", sa.Text(), nullable=False, server_default="reply"),
    )
    op.add_column(
        "turns",
        sa.Column("hidden", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_check_constraint(
        "turns_kind",
        "turns",
        "kind = 'reply' OR (kind = 'suggestion' AND author = 'agent')",
    )
    op.execute("GRANT UPDATE (hidden) ON turns TO koach_app")

    create_user_table(
        "suggestion_runs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column(
            "training_session_id",
            sa.Uuid(),
            sa.ForeignKey("entries.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "turn_id",
            sa.Uuid(),
            sa.ForeignKey("turns.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("skipped_reason", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("clock_timestamp()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("clock_timestamp()"),
        ),
    )
    op.create_check_constraint(
        "suggestion_runs_kind", "suggestion_runs", "kind IN ('progression')"
    )
    op.create_check_constraint(
        "suggestion_runs_progression",
        "suggestion_runs",
        "kind <> 'progression' OR training_session_id IS NOT NULL",
    )
    op.create_check_constraint(
        "suggestion_runs_status",
        "suggestion_runs",
        "status IN ('waiting', 'running', 'done', 'failed', 'skipped')",
    )
    op.create_check_constraint(
        "suggestion_runs_skipped_reason",
        "suggestion_runs",
        "(status = 'skipped') = (skipped_reason IS NOT NULL) AND (skipped_reason"
        " IS NULL OR skipped_reason IN ('off_day', 'read_only', 'no_sets',"
        " 'deleted', 'no_model_key'))",
    )
    op.create_index(
        "uq_suggestion_runs_progression",
        "suggestion_runs",
        ["training_session_id"],
        unique=True,
        postgresql_where=sa.text("kind = 'progression' AND deleted_at IS NULL"),
    )
    op.create_index(
        "ix_suggestion_runs_waiting",
        "suggestion_runs",
        ["user_id", "created_at"],
        postgresql_where=sa.text("status = 'waiting' AND deleted_at IS NULL"),
    )
    op.execute("REVOKE UPDATE, DELETE, TRUNCATE ON suggestion_runs FROM koach_app")
    op.execute(
        "GRANT UPDATE (status, skipped_reason, turn_id, updated_at)"
        " ON suggestion_runs TO koach_app"
    )


def downgrade() -> None:
    """Migrations are forward-only (constitution 6.5)."""
    raise NotImplementedError("Koach migrations are forward-only")
