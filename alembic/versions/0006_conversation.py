"""Conversation: Turns, tool calls and the agent mode (T19, TDD 5.7 and 8).

Revision ID: 0006
Revises: 0005
Create Date: 2026-11-29

Additive only: the release still running between migrate and deploy reads and
writes neither new table, and `profiles.agent_mode` has a default, so its
inserts still succeed.

`turns` and `tool_calls` are User data, made with `create_user_table`, so they
are audited and Delete all my data removes them by cascade. They are kept for
the life of the account: no job expires them (PRIV-9).

- One reply runs at a time per User, and at most one live reply answers a
  person's Turn: both are partial unique indexes, so two machines cannot both
  start one (constitution 3.4).
- A tool call's position is unique in its Turn, so an agent-created entry's ID,
  derived from the Turn and the position, is created once.
- `tool_calls.entry_id` has no foreign key yet: `entries` comes with T11.

Grants: new tables get `koach_app`'s default SELECT, INSERT, UPDATE, DELETE.
Turns and tool calls are never deleted in R1, so `koach_app` loses DELETE and
TRUNCATE on both; the cascade from `users` still removes them. A tool call is
written once, done or failed, so it loses UPDATE; a Turn may change only its
reply text and status, written once when the reply ends.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op
from koach.migrations import create_user_table

revision: str = "0006"
down_revision: str | Sequence[str] | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add profiles.agent_mode, turns and tool_calls, with koach_app's grants."""
    op.add_column(
        "profiles",
        sa.Column(
            "agent_mode",
            sa.Text(),
            nullable=False,
            server_default="apply_directly",
        ),
    )
    # R2 widens this to 'ask_first' (TDD 8).
    op.create_check_constraint(
        "profiles_agent_mode",
        "profiles",
        "agent_mode IN ('read_only', 'apply_directly')",
    )

    create_user_table(
        "turns",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("author", sa.Text(), nullable=False),
        sa.Column("agent_id", sa.Text(), nullable=True),
        sa.Column(
            "reply_to",
            sa.Uuid(),
            sa.ForeignKey("turns.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("text", sa.Text(), nullable=True),
        sa.Column(
            "photo_sent", sa.Boolean(), nullable=False, server_default=sa.false()
        ),
        sa.Column("status", sa.Text(), nullable=False),
        # The clock, not the transaction's start, so the person's Turn and the
        # reply started in the same transaction keep their order.
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("clock_timestamp()"),
        ),
    )
    op.create_check_constraint(
        "turns_author",
        "turns",
        "(author = 'person' AND agent_id IS NULL AND reply_to IS NULL "
        "AND status = 'done') OR (author = 'agent' AND agent_id IS NOT NULL)",
    )
    op.create_check_constraint(
        "turns_status", "turns", "status IN ('running', 'done', 'failed')"
    )
    op.create_index(
        "uq_turns_one_running_reply",
        "turns",
        ["user_id"],
        unique=True,
        postgresql_where=sa.text("status = 'running' AND deleted_at IS NULL"),
    )
    op.create_index(
        "uq_turns_one_live_reply",
        "turns",
        ["reply_to"],
        unique=True,
        postgresql_where=sa.text("status <> 'failed' AND deleted_at IS NULL"),
    )
    op.create_index("ix_turns_user_id_started_at", "turns", ["user_id", "started_at"])

    create_user_table(
        "tool_calls",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "turn_id",
            sa.Uuid(),
            sa.ForeignKey("turns.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("tool", sa.Text(), nullable=False),
        sa.Column("arguments", postgresql.JSONB(), nullable=True),
        sa.Column("result", postgresql.JSONB(), nullable=True),
        sa.Column("entry_id", sa.Uuid(), nullable=True),
        sa.Column("usual_meal_id", sa.Uuid(), nullable=True),
        sa.Column("status", sa.Text(), nullable=False),
    )
    op.create_check_constraint(
        "tool_calls_status", "tool_calls", "status IN ('done', 'failed')"
    )
    op.create_check_constraint("tool_calls_position", "tool_calls", "position >= 0")
    op.create_index(
        "uq_tool_calls_turn_id_position",
        "tool_calls",
        ["turn_id", "position"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    op.execute("REVOKE UPDATE, DELETE, TRUNCATE ON turns FROM koach_app")
    op.execute("GRANT UPDATE (text, status) ON turns TO koach_app")
    op.execute("REVOKE UPDATE, DELETE, TRUNCATE ON tool_calls FROM koach_app")


def downgrade() -> None:
    """Migrations are forward-only (constitution 6.5)."""
    raise NotImplementedError("Koach migrations are forward-only")
