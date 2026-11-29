"""Progression rules (T50, TRN-9, SEA-9, TDD R2 5.6, D30).

Revision ID: 0028
Revises: 0027
Create Date: 2026-11-29

Additive only: one new table that the release still running between migrate
and deploy neither reads nor writes.

A progression rule is the person's words for how to progress, on exactly one
scope: an activity type (kept across seasons), a system (for its season), or
an exercise in a workout template. A `CHECK` holds it to one scope, and each
scope has at most one live rule, so setting a scope's rule again replaces its
text. An exercise in a planned workout takes no rule (the service refuses it):
a planned workout reads the rule on its template's exercise.

Saving a template's exercise list replaces its `workout_exercises` rows, so a
rule moves to the new row for the same exercise; that is the one column other
than `text` and `deleted_at` that koach_app may update.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op
from koach.migrations import create_user_table

revision: str = "0028"
down_revision: str | Sequence[str] | None = "0027"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create `progression_rules`, its rules and koach_app's grants."""
    create_user_table(
        "progression_rules",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("activity_type", sa.Text(), nullable=True),
        sa.Column("system_id", sa.Uuid(), nullable=True),
        sa.Column("workout_exercise_id", sa.Uuid(), nullable=True),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_foreign_key(
        "progression_rules_system",
        "progression_rules",
        "systems",
        ["system_id", "user_id"],
        ["id", "user_id"],
        ondelete="CASCADE",
    )
    op.create_foreign_key(
        "progression_rules_workout_exercise",
        "progression_rules",
        "workout_exercises",
        ["workout_exercise_id", "user_id"],
        ["id", "user_id"],
        ondelete="CASCADE",
    )
    op.create_check_constraint(
        "progression_rules_one_scope",
        "progression_rules",
        "num_nonnulls(activity_type, system_id, workout_exercise_id) = 1",
    )
    op.create_check_constraint(
        "progression_rules_activity_type",
        "progression_rules",
        "activity_type IN ('strength', 'ride', 'run', 'walk', 'ruck', 'other')",
    )
    op.create_check_constraint(
        "progression_rules_text",
        "progression_rules",
        "char_length(text) BETWEEN 1 AND 1000",
    )
    for columns in (
        ("user_id", "activity_type"),
        ("system_id",),
        ("workout_exercise_id",),
    ):
        op.create_index(
            f"uq_progression_rules_{columns[-1]}",
            "progression_rules",
            list(columns),
            unique=True,
            postgresql_where=sa.text("deleted_at IS NULL"),
        )
    op.execute("REVOKE UPDATE, DELETE, TRUNCATE ON progression_rules FROM koach_app")
    op.execute(
        "GRANT UPDATE (text, workout_exercise_id, deleted_at)"
        " ON progression_rules TO koach_app"
    )


def downgrade() -> None:
    """Migrations are forward-only (constitution 6.5)."""
    raise NotImplementedError("Koach migrations are forward-only")
