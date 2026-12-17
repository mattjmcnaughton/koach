"""Usual meal runs: the weekly offer of meals the person keeps eating.

Revision ID: 0046
Revises: 0045
Create Date: 2026-12-17

Expand only: a new kind of suggestion run and a profile column with a
default, which the release still running between migrate and deploy neither
reads nor writes.

- `suggestion_runs.kind` admits `usual_meal`: one run per recurring meal the
  weekly scan finds, so each is its own Turn with its own offer card. A run
  skipped because a usual meal already holds its foods reads `covered`.
- `suggestion_runs.foods`: the meal's foods, normalized and sorted. It is
  what a later scan compares with, so an offer the person declined or applied
  is not made again inside their back-off window; the window is read when the
  scan runs, so changing it needs no rewrite. `meal_id` names the recorded
  meal whose portions the offer copies.
- `profiles.usual_meal_back_off_weeks`: how long after the person decides on
  an offer Koach waits before offering the same foods again; null is never.
  Matt asked for it as a setting (17 Dec 2026); 12 weeks is the default
  (recommendation).
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0046"
down_revision: str | Sequence[str] | None = "0045"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Widen `suggestion_runs` for usual meals and add the back-off setting."""
    op.add_column(
        "suggestion_runs",
        sa.Column("foods", sa.ARRAY(sa.Text()), nullable=True),
    )
    op.add_column("suggestion_runs", sa.Column("meal_id", sa.Uuid(), nullable=True))
    op.drop_constraint("suggestion_runs_kind", "suggestion_runs", type_="check")
    op.create_check_constraint(
        "suggestion_runs_kind",
        "suggestion_runs",
        "kind IN ('progression', 'usual_meal')",
    )
    op.create_check_constraint(
        "suggestion_runs_usual_meal",
        "suggestion_runs",
        "kind <> 'usual_meal' OR (foods IS NOT NULL AND meal_id IS NOT NULL)",
    )
    # `covered`: by the time the run starts, a usual meal holds its foods.
    op.drop_constraint(
        "suggestion_runs_skipped_reason", "suggestion_runs", type_="check"
    )
    op.create_check_constraint(
        "suggestion_runs_skipped_reason",
        "suggestion_runs",
        "(status = 'skipped') = (skipped_reason IS NOT NULL) AND (skipped_reason"
        " IS NULL OR skipped_reason IN ('off_day', 'read_only', 'no_sets',"
        " 'deleted', 'no_model_key', 'covered'))",
    )
    op.create_index(
        "ix_suggestion_runs_usual_meal",
        "suggestion_runs",
        ["user_id"],
        postgresql_where=sa.text("kind = 'usual_meal' AND deleted_at IS NULL"),
    )
    op.add_column(
        "profiles",
        sa.Column(
            "usual_meal_back_off_weeks",
            sa.Integer(),
            nullable=True,
            server_default=sa.text("12"),
        ),
    )
    op.create_check_constraint(
        "profiles_usual_meal_back_off_weeks",
        "profiles",
        "usual_meal_back_off_weeks IS NULL"
        " OR usual_meal_back_off_weeks BETWEEN 1 AND 104",
    )


def downgrade() -> None:
    """Migrations are forward-only (constitution 6.5)."""
    raise NotImplementedError("Koach migrations are forward-only")
