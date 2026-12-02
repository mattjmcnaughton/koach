"""Season model: systems serve goals, and run goals read best time (T71).

Revision ID: 0031
Revises: 0030
Create Date: 2026-12-02

Expand only. The release still running between migrate and deploy reads
`systems.goal_id`, which every row keeps, inserts systems with `goal_id` and
without `season_id`, and never names a best-time goal, so it works unchanged.

- `system_goals (system_id, goal_id)`: a system serves one or more goals.
  Backfilled with one row per live system from `systems.goal_id`. One live
  link per system and goal (partial unique index). koach_app may update only
  `deleted_at`, which unlinking sets, and never deletes one.
- `systems.season_id`: the season a system belongs to, backfilled through its
  goal, with a foreign key to the same User's season. Nullable here: the old
  release inserts systems without it. `systems.goal_id` becomes nullable; the
  new code keeps writing the first goal a system serves so a rollback still
  reads every system, and T84 drops it. A system the old release adds between
  migrate and deploy has no link and no season until the same backfill runs
  again, which T84 does before its drop (`BACKFILL` below is idempotent).
- `goals.reads = 'best_time'` with `goals.distance_m`: an at-most achievement
  over a distance in metres, its threshold in seconds.

The backfill updates `systems` and inserts `system_goals` with their audit
triggers off, inside this migration's transaction: `koach_audit()` refuses a
write without an actor, and moving data between columns is not anyone's write.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op
from koach.migrations import create_user_table

revision: str = "0031"
down_revision: str | Sequence[str] | None = "0030"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Idempotent, so T84 can run it again before dropping `systems.goal_id`.
BACKFILL = (
    """
    UPDATE systems SET season_id = goals.season_id
    FROM goals
    WHERE goals.id = systems.goal_id AND goals.user_id = systems.user_id
      AND systems.season_id IS NULL
    """,
    """
    INSERT INTO system_goals (id, system_id, goal_id, user_id)
    SELECT gen_random_uuid(), systems.id, systems.goal_id, systems.user_id
    FROM systems
    WHERE systems.goal_id IS NOT NULL
      AND NOT EXISTS (
        SELECT 1 FROM system_goals
        WHERE system_goals.system_id = systems.id
          AND system_goals.goal_id = systems.goal_id
          AND system_goals.deleted_at IS NULL
      )
    """,
)

# The goal kinds and readings allowed (D18, T71): 0009's, plus best time.
_GOAL_READING = """
    (reads = 'personal_record' AND kind = 'reach' AND direction = 'at_least'
        AND exercise_id IS NOT NULL AND reps IS NOT NULL AND unit IS NULL)
    OR (reads = 'body_weight' AND exercise_id IS NULL AND reps IS NULL
        AND unit IS NULL)
    OR (reads = 'goal_values' AND exercise_id IS NULL AND reps IS NULL
        AND unit IS NOT NULL AND btrim(unit) <> '')
    OR (reads = 'best_time' AND kind = 'reach' AND direction = 'at_most'
        AND exercise_id IS NULL AND reps IS NULL AND unit IS NULL
        AND threshold > 0)
"""


def upgrade() -> None:
    """Add the link table, the season and best-time columns, and backfill."""
    create_user_table(
        "system_goals",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("system_id", sa.Uuid(), nullable=False),
        sa.Column("goal_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    for parent, column in (("systems", "system_id"), ("goals", "goal_id")):
        op.create_foreign_key(
            f"system_goals_{parent.rstrip('s')}",
            "system_goals",
            parent,
            [column, "user_id"],
            ["id", "user_id"],
            ondelete="CASCADE",
        )
        op.create_index(f"ix_system_goals_{column}", "system_goals", [column])
    op.create_index(
        "uq_system_goals_link",
        "system_goals",
        ["system_id", "goal_id"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.execute("REVOKE UPDATE, DELETE, TRUNCATE ON system_goals FROM koach_app")
    op.execute("GRANT UPDATE (deleted_at) ON system_goals TO koach_app")

    op.add_column("systems", sa.Column("season_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "systems_season",
        "systems",
        "seasons",
        ["season_id", "user_id"],
        ["id", "user_id"],
        ondelete="CASCADE",
    )
    op.create_index("ix_systems_season_id", "systems", ["season_id"])
    op.alter_column("systems", "goal_id", nullable=True)
    op.execute("GRANT UPDATE (goal_id) ON systems TO koach_app")

    op.execute("ALTER TABLE systems DISABLE TRIGGER systems_audit")
    op.execute("ALTER TABLE system_goals DISABLE TRIGGER system_goals_audit")
    for statement in BACKFILL:
        op.execute(statement)
    op.execute("ALTER TABLE systems ENABLE TRIGGER systems_audit")
    op.execute("ALTER TABLE system_goals ENABLE TRIGGER system_goals_audit")

    op.add_column("goals", sa.Column("distance_m", sa.Numeric(), nullable=True))
    op.drop_constraint("goals_reads", "goals", type_="check")
    op.create_check_constraint(
        "goals_reads",
        "goals",
        "reads IN ('personal_record', 'body_weight', 'goal_values', 'best_time')",
    )
    op.drop_constraint("goals_reading", "goals", type_="check")
    op.create_check_constraint("goals_reading", "goals", _GOAL_READING)
    op.create_check_constraint(
        "goals_distance",
        "goals",
        "(reads = 'best_time') = (distance_m IS NOT NULL)"
        " AND (distance_m IS NULL OR distance_m > 0)",
    )


def downgrade() -> None:
    """Migrations are forward-only (constitution 6.5)."""
    raise NotImplementedError("Koach migrations are forward-only")
