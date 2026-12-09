"""Exercise notes: the person's own note on one exercise in one session.

Revision ID: 0045
Revises: 0044
Create Date: 2026-12-09

Expand only: a new table that the release still running between migrate and
deploy neither reads nor writes.

- `exercise_notes`: at most one live note per exercise per training session,
  free text the person wrote while lifting ("left shoulder pinched at 185").
  The session's own note stays on `training_sessions.note`; this one belongs
  beside the exercise, so the next session shows it under "last time".
- It cascades with its session and its exercise, and with the User through
  `user_id`, so Delete all my data removes it. A note is edited in place, so
  koach_app may update `note` and `deleted_at`, nothing else.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op
from koach.migrations import create_user_table

revision: str = "0045"
down_revision: str | Sequence[str] | None = "0044"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create `exercise_notes` with its checks, index and grants."""
    create_user_table(
        "exercise_notes",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("exercise_id", sa.Uuid(), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
    )
    op.create_foreign_key(
        "exercise_notes_session",
        "exercise_notes",
        "training_sessions",
        ["session_id", "user_id"],
        ["id", "user_id"],
        ondelete="CASCADE",
    )
    op.create_foreign_key(
        "exercise_notes_exercise",
        "exercise_notes",
        "exercises",
        ["exercise_id", "user_id"],
        ["id", "user_id"],
        ondelete="CASCADE",
    )
    op.create_check_constraint(
        "exercise_notes_note",
        "exercise_notes",
        "length(btrim(note)) BETWEEN 1 AND 4000",
    )
    op.create_index(
        "uq_exercise_notes_session_exercise",
        "exercise_notes",
        ["session_id", "exercise_id"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.execute("REVOKE UPDATE, DELETE, TRUNCATE ON exercise_notes FROM koach_app")
    op.execute("GRANT UPDATE (note, deleted_at) ON exercise_notes TO koach_app")


def downgrade() -> None:
    """Migrations are forward-only (constitution 6.5)."""
    raise NotImplementedError("Koach migrations are forward-only")
