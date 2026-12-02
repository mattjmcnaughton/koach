"""Session → goal links and focus (T72).

Revision ID: 0032
Revises: 0031
Create Date: 2026-12-02

Expand only. The release still running between migrate and deploy inserts
entries without `goal_links`, which defaults to `undecided`, and templates and
planned workouts without `focus_goal_id`, which stays null; it reads none of
the new tables, so it works unchanged. Nothing is backfilled: every old entry
is `undecided` (T76 links Matt's recent sessions through the service).

- `entry_goals (entry_id, goal_id, is_focus, source)`: the goals an entry
  served, generic over entry kinds. At most one live link per entry and goal,
  and at most one live focus per entry (partial unique indexes). `source` is
  `plan` (copied from the planned workout it fulfils), `inferred` (a goal the
  session could move), `person` or `agent`.
- `entries.goal_links`: `undecided` (the default), `linked` or `none` (the
  person's explicit No goal). Unknown is never no.
- `workout_templates.focus_goal_id`, `planned_workouts.focus_goal_id`, and
  `template_goals` / `planned_workout_goals`: the goals a workout counts
  toward by default, its focus among them. Planning copies a template's.

Link rows are never updated except to soft-delete them, so koach_app may
update only `deleted_at` and never deletes one.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op
from koach.migrations import create_user_table

revision: str = "0032"
down_revision: str | Sequence[str] | None = "0031"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _created_at() -> sa.Column:
    return sa.Column(
        "created_at",
        sa.DateTime(timezone=True),
        nullable=False,
        server_default=sa.func.now(),
    )


def _link_columns(owner: str) -> tuple[sa.Column, sa.Column, sa.Column]:
    return (
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(owner, sa.Uuid(), nullable=False),
        sa.Column("goal_id", sa.Uuid(), nullable=False),
    )


def _link_table(name: str, owner: str, owner_table: str) -> None:
    """Keys, indexes and grants of a link from an owner row to goals it serves.

    One live row per owner and goal; koach_app only soft-deletes one.
    """
    for parent, column in ((owner_table, owner), ("goals", "goal_id")):
        op.create_foreign_key(
            f"{name}_{column.removesuffix('_id')}",
            name,
            parent,
            [column, "user_id"],
            ["id", "user_id"],
            ondelete="CASCADE",
        )
    op.create_index(f"ix_{name}_goal_id", name, ["goal_id"])
    op.create_index(
        f"uq_{name}_link",
        name,
        [owner, "goal_id"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.execute(f"REVOKE UPDATE, DELETE, TRUNCATE ON {name} FROM koach_app")
    op.execute(f"GRANT UPDATE (deleted_at) ON {name} TO koach_app")


def upgrade() -> None:
    """Add the link tables, `entries.goal_links` and the workouts' focus."""
    create_user_table(
        "entry_goals",
        *_link_columns("entry_id"),
        sa.Column("is_focus", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("source", sa.Text(), nullable=False),
        _created_at(),
    )
    _link_table("entry_goals", "entry_id", "entries")
    op.create_check_constraint(
        "entry_goals_source",
        "entry_goals",
        "source IN ('plan', 'inferred', 'person', 'agent')",
    )
    op.create_index(
        "uq_entry_goals_focus",
        "entry_goals",
        ["entry_id"],
        unique=True,
        postgresql_where=sa.text("is_focus AND deleted_at IS NULL"),
    )

    # A constant default: no table rewrite, and every old row is undecided.
    op.add_column(
        "entries",
        sa.Column("goal_links", sa.Text(), nullable=False, server_default="undecided"),
    )
    op.create_check_constraint(
        "entries_goal_links",
        "entries",
        "goal_links IN ('undecided', 'linked', 'none')",
    )
    op.execute("GRANT UPDATE (goal_links) ON entries TO koach_app")

    for table in ("workout_templates", "planned_workouts"):
        op.add_column(table, sa.Column("focus_goal_id", sa.Uuid(), nullable=True))
        op.create_foreign_key(
            f"{table}_focus_goal",
            table,
            "goals",
            ["focus_goal_id", "user_id"],
            ["id", "user_id"],
        )
        op.create_index(f"ix_{table}_focus_goal_id", table, ["focus_goal_id"])
        op.execute(f"GRANT UPDATE (focus_goal_id) ON {table} TO koach_app")

    create_user_table("template_goals", *_link_columns("template_id"), _created_at())
    _link_table("template_goals", "template_id", "workout_templates")
    create_user_table(
        "planned_workout_goals", *_link_columns("planned_workout_id"), _created_at()
    )
    _link_table("planned_workout_goals", "planned_workout_id", "planned_workouts")


def downgrade() -> None:
    """Migrations are forward-only (constitution 6.5)."""
    raise NotImplementedError("Koach migrations are forward-only")
