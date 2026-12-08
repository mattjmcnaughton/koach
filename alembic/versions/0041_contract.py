"""Contract (T84, issue #16): drop `systems.goal_id`, require a Turn's conversation.

Revision ID: 0041
Revises: 0040
Create Date: 2026-12-08

Runs after the release that stops reading and writing `systems.goal_id`; the
release still running then names a conversation on every Turn (T81).

- 0031's backfill runs once more, so a system the release before T71 added has
  its season and its link, then `systems.goal_id` is dropped.
- `turns.conversation_id` becomes NOT NULL, and the trigger that filed Turns
  from the release before T81 goes with it (ADR 0017).
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0041"
down_revision: str | Sequence[str] | None = "0040"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# 0031's `BACKFILL`, unchanged.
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


def upgrade() -> None:
    """Backfill and drop `systems.goal_id`; make `turns.conversation_id` NOT NULL."""
    op.execute("ALTER TABLE systems DISABLE TRIGGER systems_audit")
    op.execute("ALTER TABLE system_goals DISABLE TRIGGER system_goals_audit")
    for statement in BACKFILL:
        op.execute(statement)
    op.execute("ALTER TABLE systems ENABLE TRIGGER systems_audit")
    op.execute("ALTER TABLE system_goals ENABLE TRIGGER system_goals_audit")
    op.drop_column("systems", "goal_id")

    op.execute("DROP TRIGGER turns_file_in_conversation ON turns")
    op.execute("DROP FUNCTION turns_file_in_conversation()")
    op.alter_column("turns", "conversation_id", nullable=False)


def downgrade() -> None:
    """Migrations are forward-only (constitution 6.5)."""
    raise NotImplementedError("Koach migrations are forward-only")
