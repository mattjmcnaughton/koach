"""Plan items, planned workouts, planned rest and outcomes (T15, TDD 5.5).

Revision ID: 0018
Revises: 0017
Create Date: 2026-11-29

Provisional number: the merge queue sets the final one at landing.

Additive only: three new tables, `workout_exercises.planned_workout_id`'s
foreign key (no row sets it yet), and a unique constraint on `entries (id,
user_id)` that every existing row already satisfies. The release still running
between migrate and deploy reads and writes none of the new tables.

Class tables, as entries are (ADR 0006): `plan_items` holds what every plan
item has, its kind (`workout` or `rest`) and local date (constitution 6.1,
U10); `planned_workouts` is the child of a workout, keyed by its ID, with its
activity type, its name and the template it was planned from, which R2's
"this and later weeks" reads. Planned rest has no child: it is the row itself
(constitution 1.3). A planned workout's exercises and set targets are rows of
`workout_exercises` and `set_targets` that it owns, copied from the template
when planned (constitution 1.7).

`outcomes` holds the person's account of a plan item: done, partly done,
skipped (with an optional reason) or replaced (linked to the entry that
happened instead), with its source (PLAN-2, constitution 1.4). A plan item has
at most one live outcome (U14), so two at once leave one. Changing an outcome
soft-deletes the old row and inserts the new; clearing soft-deletes it, and the
plan item is unrecorded again. `entry_id` links the entry that fulfils or
replaced it, on any date (PLAN-6), and is empty for planned rest marked done.

One live planned rest per date: a second Rest day on a date is the first.

Grants: `koach_app` keeps SELECT and INSERT, loses DELETE and TRUNCATE, and may
UPDATE only what a revision changes: a plan item's date, time and
`deleted_at`, a planned workout's name and activity type, and an outcome's
`deleted_at`. Recording an outcome writes only `outcomes`, so it can never
change what a plan item intended (constitution 1.2).
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op
from koach.migrations import create_user_table

revision: str = "0018"
down_revision: str | Sequence[str] | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ACTIVITY_TYPES = "('strength', 'ride', 'run', 'walk', 'ruck', 'other')"


def upgrade() -> None:
    """Create the three tables, link planned workouts' lists, restrict grants."""
    create_user_table(
        "plan_items",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("local_date", sa.Date(), nullable=False),
        sa.Column("local_time", sa.Time(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_unique_constraint(
        "uq_plan_items_id_user_id", "plan_items", ["id", "user_id"]
    )
    op.create_check_constraint(
        "plan_items_kind", "plan_items", "kind IN ('workout', 'rest')"
    )
    op.create_index("ix_plan_items_date", "plan_items", ["user_id", "local_date"])
    op.create_index(
        "uq_plan_items_rest_date",
        "plan_items",
        ["user_id", "local_date"],
        unique=True,
        postgresql_where=sa.text("kind = 'rest' AND deleted_at IS NULL"),
    )

    create_user_table(
        "planned_workouts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("activity_type", sa.Text(), nullable=False),
        sa.Column("template_id", sa.Uuid(), nullable=True),
    )
    op.create_unique_constraint(
        "uq_planned_workouts_id_user_id", "planned_workouts", ["id", "user_id"]
    )
    op.create_foreign_key(
        "planned_workouts_plan_item",
        "planned_workouts",
        "plan_items",
        ["id", "user_id"],
        ["id", "user_id"],
        ondelete="CASCADE",
    )
    # Templates are only soft-deleted, so the plan keeps naming its template;
    # Delete all my data removes both in one statement.
    op.create_foreign_key(
        "planned_workouts_template",
        "planned_workouts",
        "workout_templates",
        ["template_id", "user_id"],
        ["id", "user_id"],
    )
    op.create_check_constraint(
        "planned_workouts_name",
        "planned_workouts",
        "length(btrim(name)) BETWEEN 1 AND 80",
    )
    op.create_check_constraint(
        "planned_workouts_activity_type",
        "planned_workouts",
        f"activity_type IN {ACTIVITY_TYPES}",
    )
    op.create_foreign_key(
        "workout_exercises_planned_workout",
        "workout_exercises",
        "planned_workouts",
        ["planned_workout_id", "user_id"],
        ["id", "user_id"],
        ondelete="CASCADE",
    )

    op.create_unique_constraint("uq_entries_id_user_id", "entries", ["id", "user_id"])
    create_user_table(
        "outcomes",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("plan_item_id", sa.Uuid(), nullable=False),
        sa.Column("outcome", sa.Text(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("entry_id", sa.Uuid(), nullable=True),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("agent_id", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_foreign_key(
        "outcomes_plan_item",
        "outcomes",
        "plan_items",
        ["plan_item_id", "user_id"],
        ["id", "user_id"],
        ondelete="CASCADE",
    )
    op.create_foreign_key(
        "outcomes_entry",
        "outcomes",
        "entries",
        ["entry_id", "user_id"],
        ["id", "user_id"],
        ondelete="CASCADE",
    )
    for name, condition in (
        ("outcome", "outcome IN ('done', 'partly_done', 'skipped', 'replaced')"),
        ("source", "source IN ('person', 'agent', 'device')"),
        ("agent", "(source = 'agent') = (agent_id IS NOT NULL)"),
        ("reason", "reason IS NULL OR (outcome = 'skipped' AND length(reason) <= 500)"),
        ("skipped_has_no_entry", "outcome <> 'skipped' OR entry_id IS NULL"),
        ("replaced_has_entry", "outcome <> 'replaced' OR entry_id IS NOT NULL"),
    ):
        op.create_check_constraint(f"outcomes_{name}", "outcomes", condition)
    op.create_index(
        "uq_outcomes_plan_item",
        "outcomes",
        ["plan_item_id"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.create_index("ix_outcomes_entry", "outcomes", ["user_id", "entry_id"])

    for table, columns in (
        ("plan_items", "local_date, local_time, deleted_at"),
        ("planned_workouts", "name, activity_type"),
        ("outcomes", "deleted_at"),
    ):
        op.execute(f"REVOKE UPDATE, DELETE, TRUNCATE ON {table} FROM koach_app")
        op.execute(f"GRANT UPDATE ({columns}) ON {table} TO koach_app")


def downgrade() -> None:
    """Migrations are forward-only (constitution 6.5)."""
    raise NotImplementedError("Koach migrations are forward-only")
