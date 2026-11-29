"""Programs, their slots and runs, and program planned workouts (T48, TDD R2 5.5).

Revision ID: 0024
Revises: 0022
Create Date: 2026-11-29

Provisional number: T57 takes 0023, and the merge queue sets the final number
and `down_revision` at landing.

Additive only. The release still running between migrate and deploy reads and
writes none of the new tables, inserts planned workouts without the two new
nullable columns, and inserts offer writes without `count`, which defaults
to 1, the count every write had before.

- `programs`: a name, an optional system (SEA-2a) and 1 to 52 weeks.
- `program_slots`: a template on a weekday (1 = Monday) of a week, ordered by
  `position`; live positions are unique per week and weekday, so of two
  overlapping slot list saves the later conflicts (D3).
- `program_runs`: one start of a program on a date; the same program can
  start again.
- `planned_workouts.program_run_id` and `program_week`: set when a run plans
  the workout, which "this and later weeks" reads. `template_id` already
  exists (T15).
- `offer_writes.count`: how many of its noun a drafted write makes, so a
  program start's line counts its workouts ("8 workouts").

Grants: `koach_app` keeps SELECT and INSERT on the new tables and loses DELETE
and TRUNCATE; it may UPDATE only a program's name, system, weeks and
`deleted_at`, and the `deleted_at` of slots and runs: a slot list is replaced,
never edited in place. The new planned workout columns are set on insert only.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op
from koach.migrations import create_user_table

revision: str = "0024"
down_revision: str | Sequence[str] | None = "0022"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _created_at() -> sa.Column:
    return sa.Column(
        "created_at",
        sa.DateTime(timezone=True),
        nullable=False,
        server_default=sa.func.now(),
    )


def upgrade() -> None:
    """Create the three tables, link planned workouts to runs, count offer writes."""
    create_user_table(
        "programs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("system_id", sa.Uuid(), nullable=True),
        sa.Column("weeks", sa.Integer(), nullable=False),
        _created_at(),
    )
    op.create_unique_constraint("uq_programs_id_user_id", "programs", ["id", "user_id"])
    op.create_foreign_key(
        "programs_system",
        "programs",
        "systems",
        ["system_id", "user_id"],
        ["id", "user_id"],
    )
    op.create_check_constraint(
        "programs_name", "programs", "length(btrim(name)) BETWEEN 1 AND 80"
    )
    op.create_check_constraint("programs_weeks", "programs", "weeks BETWEEN 1 AND 52")

    create_user_table(
        "program_slots",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("program_id", sa.Uuid(), nullable=False),
        sa.Column("week", sa.Integer(), nullable=False),
        sa.Column("weekday", sa.Integer(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("template_id", sa.Uuid(), nullable=False),
    )
    op.create_foreign_key(
        "program_slots_program",
        "program_slots",
        "programs",
        ["program_id", "user_id"],
        ["id", "user_id"],
        ondelete="CASCADE",
    )
    # Templates are only soft-deleted; Delete all my data removes both at once.
    op.create_foreign_key(
        "program_slots_template",
        "program_slots",
        "workout_templates",
        ["template_id", "user_id"],
        ["id", "user_id"],
    )
    for name, condition in (
        ("week", "week BETWEEN 1 AND 52"),
        ("weekday", "weekday BETWEEN 1 AND 7"),
        ("position", "position >= 0"),
    ):
        op.create_check_constraint(f"program_slots_{name}", "program_slots", condition)
    op.create_index(
        "uq_program_slots_position",
        "program_slots",
        ["program_id", "week", "weekday", "position"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    create_user_table(
        "program_runs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("program_id", sa.Uuid(), nullable=False),
        sa.Column("starts_on", sa.Date(), nullable=False),
        _created_at(),
    )
    op.create_unique_constraint(
        "uq_program_runs_id_user_id", "program_runs", ["id", "user_id"]
    )
    op.create_foreign_key(
        "program_runs_program",
        "program_runs",
        "programs",
        ["program_id", "user_id"],
        ["id", "user_id"],
        ondelete="CASCADE",
    )

    op.add_column(
        "planned_workouts", sa.Column("program_run_id", sa.Uuid(), nullable=True)
    )
    op.add_column(
        "planned_workouts", sa.Column("program_week", sa.Integer(), nullable=True)
    )
    op.create_foreign_key(
        "planned_workouts_program_run",
        "planned_workouts",
        "program_runs",
        ["program_run_id", "user_id"],
        ["id", "user_id"],
    )
    op.create_check_constraint(
        "planned_workouts_program_week",
        "planned_workouts",
        "(program_run_id IS NULL) = (program_week IS NULL) AND program_week >= 1",
    )
    op.create_index(
        "ix_planned_workouts_program_run",
        "planned_workouts",
        ["user_id", "program_run_id"],
        postgresql_where=sa.text("program_run_id IS NOT NULL"),
    )

    op.add_column(
        "offer_writes",
        sa.Column("count", sa.Integer(), nullable=False, server_default="1"),
    )
    op.create_check_constraint("offer_writes_count", "offer_writes", "count >= 0")

    for table, columns in (
        ("programs", "name, system_id, weeks, deleted_at"),
        ("program_slots", "deleted_at"),
        ("program_runs", "deleted_at"),
    ):
        op.execute(f"REVOKE UPDATE, DELETE, TRUNCATE ON {table} FROM koach_app")
        op.execute(f"GRANT UPDATE ({columns}) ON {table} TO koach_app")


def downgrade() -> None:
    """Migrations are forward-only (constitution 6.5)."""
    raise NotImplementedError("Koach migrations are forward-only")
