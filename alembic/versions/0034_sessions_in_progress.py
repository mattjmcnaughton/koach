"""Sessions in progress: a live workout lives on the server (T74).

Revision ID: 0034
Revises: 0033
Create Date: 2026-12-02

Expand only, with a backfill. The release still running between migrate and
deploy writes none of the new columns: its inserts take `finished_at`'s
default, `now()`, so every session it records reads as finished, as every
session before this did. Nothing it reads changes.

- `training_sessions.started_at`: when a live workout started; null for a
  session recorded after the fact.
- `training_sessions.finished_at`: null means **in progress**. Every existing
  row is backfilled as finished, at its entry's `created_at`, with the audit
  trigger off (a backfill, not anyone's write). New rows default to `now()`.
- `training_sessions.started_from_plan_item_id`: the plan item a live workout
  was started from, so Finish can write its outcome. The outcome stays the
  only link from a plan to a finished session (core refactor plan 1.3); this
  column only says where an unfinished one came from.
  `ON DELETE SET NULL (started_from_plan_item_id)` keeps the session if the
  plan item is ever hard-deleted.
- At most one session in progress per person: a partial unique index over
  live rows. An in-progress session has started.

Grants: koach_app may set `finished_at` (Finish) and, on `recorded_sets`, a
set's values (`set_type`, `reps`, `duration_seconds`, `distance_m`,
`load_kg`, `effort`, and `position` for a removed set ticked again after
another took its place), so a live set ticked again with a new value is edited
in place under its own ID. Until now sets were only replaced whole; the audit
log keeps every before and after either way.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0034"
down_revision: str | Sequence[str] | None = "0033"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the columns, backfill old sessions as finished, and grant."""
    for column in ("started_at", "finished_at"):
        op.add_column(
            "training_sessions",
            sa.Column(column, sa.DateTime(timezone=True), nullable=True),
        )
    op.execute("ALTER TABLE training_sessions DISABLE TRIGGER training_sessions_audit")
    op.execute(
        """
        UPDATE training_sessions SET finished_at = entries.created_at
        FROM entries
        WHERE entries.id = training_sessions.id
          AND entries.user_id = training_sessions.user_id
          AND training_sessions.finished_at IS NULL
        """
    )
    op.execute("ALTER TABLE training_sessions ENABLE TRIGGER training_sessions_audit")
    op.alter_column("training_sessions", "finished_at", server_default=sa.func.now())
    op.create_check_constraint(
        "training_sessions_in_progress_started",
        "training_sessions",
        "finished_at IS NOT NULL OR started_at IS NOT NULL",
    )
    op.create_index(
        "uq_training_sessions_in_progress",
        "training_sessions",
        ["user_id"],
        unique=True,
        postgresql_where=sa.text("finished_at IS NULL AND deleted_at IS NULL"),
    )

    op.add_column(
        "training_sessions",
        sa.Column("started_from_plan_item_id", sa.Uuid(), nullable=True),
    )
    # A column list on SET NULL (Postgres 15+) leaves `user_id` alone.
    op.execute(
        "ALTER TABLE training_sessions ADD CONSTRAINT training_sessions_plan_item"
        " FOREIGN KEY (started_from_plan_item_id, user_id)"
        " REFERENCES plan_items (id, user_id)"
        " ON DELETE SET NULL (started_from_plan_item_id)"
    )
    op.create_index(
        "ix_training_sessions_started_from_plan_item_id",
        "training_sessions",
        ["started_from_plan_item_id"],
    )

    op.execute("GRANT UPDATE (finished_at) ON training_sessions TO koach_app")
    op.execute(
        "GRANT UPDATE (set_type, reps, duration_seconds, distance_m, load_kg, effort,"
        " position) ON recorded_sets TO koach_app"
    )


def downgrade() -> None:
    """Migrations are forward-only (constitution 6.5)."""
    raise NotImplementedError("Koach migrations are forward-only")
