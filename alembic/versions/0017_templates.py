"""Workout templates, workout exercises and set targets (T14, D3, TDD 5.6).

Revision ID: 0017
Revises: 0016
Create Date: 2026-11-29

Provisional number: the merge queue sets the final one at landing.

Additive only: three new tables that the release still running between migrate
and deploy neither reads nor writes.

`workout_exercises` and `set_targets` are the one shape templates and, from
T15, planned workouts share. A workout exercise belongs to exactly one of the
two (CHECK); T15 adds `planned_workout_id`'s foreign key with its table. Each
foreign key carries the User, so no row can name another User's template,
exercise or workout exercise.

A save replaces the whole list: it soft-deletes the live rows and inserts new
ones. Live positions are unique, `(template_id, position)`,
`(planned_workout_id, position)` and `(workout_exercise_id, position)`, so of
two overlapping saves the later gets a conflict, and its retry replaces the
list again (D3).

`CHECK`s: reps at least 1, `reps_min` at most `reps_max`, a percentage above 0
and at most 100, and load columns that match `load_kind`. R1 refuses
`percent` in the service; R2 (T47) accepts it with no schema change.

Grants: `koach_app` keeps SELECT and INSERT, loses DELETE and TRUNCATE (nothing
is hard-deleted but by Delete all my data's cascade, which runs as the owner),
and may UPDATE only a template's name, activity type and `deleted_at`, and the
`deleted_at` of the list rows: lists are replaced, never edited in place.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op
from koach.migrations import create_user_table

revision: str = "0017"
down_revision: str | Sequence[str] | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create the three tables and restrict koach_app's grants on them."""
    create_user_table(
        "workout_templates",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("activity_type", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_unique_constraint(
        "uq_workout_templates_id_user_id", "workout_templates", ["id", "user_id"]
    )
    op.create_check_constraint(
        "workout_templates_name",
        "workout_templates",
        "length(btrim(name)) BETWEEN 1 AND 80",
    )
    op.create_check_constraint(
        "workout_templates_activity_type",
        "workout_templates",
        "activity_type IN ('strength', 'ride', 'run', 'walk', 'ruck', 'other')",
    )

    create_user_table(
        "workout_exercises",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("template_id", sa.Uuid(), nullable=True),
        sa.Column("planned_workout_id", sa.Uuid(), nullable=True),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("exercise_id", sa.Uuid(), nullable=False),
    )
    op.create_unique_constraint(
        "uq_workout_exercises_id_user_id", "workout_exercises", ["id", "user_id"]
    )
    op.create_foreign_key(
        "workout_exercises_template",
        "workout_exercises",
        "workout_templates",
        ["template_id", "user_id"],
        ["id", "user_id"],
        ondelete="CASCADE",
    )
    op.create_foreign_key(
        "workout_exercises_exercise",
        "workout_exercises",
        "exercises",
        ["exercise_id", "user_id"],
        ["id", "user_id"],
        ondelete="CASCADE",
    )
    op.create_check_constraint(
        "workout_exercises_one_owner",
        "workout_exercises",
        "num_nonnulls(template_id, planned_workout_id) = 1",
    )
    op.create_check_constraint(
        "workout_exercises_position", "workout_exercises", "position >= 0"
    )
    op.create_index(
        "uq_workout_exercises_template_position",
        "workout_exercises",
        ["template_id", "position"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL AND template_id IS NOT NULL"),
    )
    op.create_index(
        "uq_workout_exercises_planned_position",
        "workout_exercises",
        ["planned_workout_id", "position"],
        unique=True,
        postgresql_where=sa.text(
            "deleted_at IS NULL AND planned_workout_id IS NOT NULL"
        ),
    )
    op.create_index(
        "ix_workout_exercises_exercise",
        "workout_exercises",
        ["user_id", "exercise_id"],
    )

    create_user_table(
        "set_targets",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("workout_exercise_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("set_type", sa.Text(), nullable=False),
        sa.Column("reps_min", sa.Integer(), nullable=True),
        sa.Column("reps_max", sa.Integer(), nullable=True),
        sa.Column("amrap", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("duration_seconds", sa.Integer(), nullable=True),
        sa.Column("distance_m", sa.Numeric(), nullable=True),
        sa.Column("load_kind", sa.Text(), nullable=True),
        sa.Column("load_kg", sa.Numeric(), nullable=True),
        sa.Column("load_percent", sa.Numeric(), nullable=True),
        sa.Column("rest_seconds", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "set_targets_workout_exercise",
        "set_targets",
        "workout_exercises",
        ["workout_exercise_id", "user_id"],
        ["id", "user_id"],
        ondelete="CASCADE",
    )
    for name, condition in (
        ("set_type", "set_type IN ('warm_up', 'working')"),
        ("position", "position >= 0"),
        ("reps", "reps_min >= 1 AND reps_max >= 1"),
        ("reps_order", "reps_min <= reps_max"),
        ("duration", "duration_seconds > 0"),
        ("distance", "distance_m > 0"),
        ("rest", "rest_seconds >= 0"),
        ("load_kind", "load_kind IN ('absolute', 'percent')"),
        ("load_kg", "load_kg >= 0"),
        ("load_percent", "load_percent > 0 AND load_percent <= 100"),
        (
            "load_matches_kind",
            # A CASE, not ORs: `NULL = 'absolute'` is NULL, which a CHECK passes.
            "CASE load_kind"
            " WHEN 'absolute' THEN load_kg IS NOT NULL AND load_percent IS NULL"
            " WHEN 'percent' THEN load_percent IS NOT NULL AND load_kg IS NULL"
            " ELSE load_kg IS NULL AND load_percent IS NULL END",
        ),
        (
            "one_amount",
            "num_nonnulls(coalesce(reps_min, reps_max), duration_seconds,"
            " distance_m) <= 1",
        ),
    ):
        op.create_check_constraint(f"set_targets_{name}", "set_targets", condition)
    op.create_index(
        "uq_set_targets_position",
        "set_targets",
        ["workout_exercise_id", "position"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    for table, columns in (
        ("workout_templates", "name, activity_type, deleted_at"),
        ("workout_exercises", "deleted_at"),
        ("set_targets", "deleted_at"),
    ):
        op.execute(f"REVOKE UPDATE, DELETE, TRUNCATE ON {table} FROM koach_app")
        op.execute(f"GRANT UPDATE ({columns}) ON {table} TO koach_app")


def downgrade() -> None:
    """Migrations are forward-only (constitution 6.5)."""
    raise NotImplementedError("Koach migrations are forward-only")
