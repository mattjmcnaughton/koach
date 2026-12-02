"""Conversations: Turns belong to one of several conversations (T81).

Revision ID: 0035
Revises: 0034
Create Date: 2026-12-02

Expand only, with a backfill (core refactor plan 1.5, ADR 0017).

- `conversations`: User data, made with `create_user_table`, so it is audited
  and Delete all my data removes it by cascade. `started_by` is `person`,
  `external_agent` (one per agent, named after it) or `suggestion_run` (one per
  run). `last_turn_at` is the newest Turn's start, kept by a trigger in the
  same transaction as each Turn, so Tell Koach's 2-hour rule reads one indexed
  row. `seen_at` is when the person last opened it: a conversation an agent
  or a suggestion run added to since shows a dot.
- `turns.conversation_id` (nullable until T84's contract) and
  `turns.photo_count` (0-4; `photo_sent` stays, written alongside, so the
  release still running reads what it always did).
- **Backfill**, with the audit triggers off (a backfill, not anyone's write):
  each external agent's Turns move into a conversation of its own, named after
  its key or connection; every other Turn moves into one first conversation,
  **Koach**. `photo_count` is 1 where a photo was sent.
- **The release still running** between migrate and deploy inserts Turns with
  no conversation. A `BEFORE INSERT` trigger files them as the backfill would:
  a reply with its person's Turn, an external agent's Turn in its own
  conversation, and anything else in the person's newest conversation,
  creating the conversation when there is none. New code always names one, so
  the trigger then never acts; T84 drops it with the `NOT NULL`.

Grants: koach_app may change a conversation's title, archive and seen times
and its turn times (the trigger, running as the inserting role, writes those),
and may delete nothing.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op
from koach.migrations import create_user_table

revision: str = "0035"
down_revision: str | Sequence[str] | None = "0034"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add conversations, file every Turn in one, and keep them current."""
    create_user_table(
        "conversations",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("started_by", sa.Text(), nullable=False),
        sa.Column("agent_id", sa.Text(), nullable=True),
        sa.Column(
            "suggestion_run_id",
            sa.Uuid(),
            sa.ForeignKey("suggestion_runs.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("clock_timestamp()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("clock_timestamp()"),
        ),
        sa.Column("last_turn_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("seen_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_check_constraint(
        "conversations_started_by",
        "conversations",
        "(started_by = 'person' AND agent_id IS NULL AND suggestion_run_id IS NULL)"
        " OR (started_by = 'external_agent' AND agent_id IS NOT NULL"
        " AND suggestion_run_id IS NULL)"
        " OR (started_by = 'suggestion_run' AND suggestion_run_id IS NOT NULL)",
    )
    op.create_check_constraint(
        "conversations_title",
        "conversations",
        "char_length(title) BETWEEN 1 AND 120",
    )
    op.create_index(
        "uq_conversations_agent",
        "conversations",
        ["user_id", "agent_id"],
        unique=True,
        postgresql_where=sa.text(
            "started_by = 'external_agent' AND deleted_at IS NULL"
        ),
    )
    op.create_index(
        "uq_conversations_suggestion_run",
        "conversations",
        ["suggestion_run_id"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.create_index(
        "ix_conversations_user_id_last_turn_at",
        "conversations",
        ["user_id", sa.text("last_turn_at DESC NULLS LAST")],
    )

    op.add_column(
        "turns",
        sa.Column(
            "conversation_id",
            sa.Uuid(),
            sa.ForeignKey("conversations.id", ondelete="CASCADE"),
            nullable=True,
        ),
    )
    op.add_column(
        "turns",
        sa.Column("photo_count", sa.SmallInteger(), nullable=False, server_default="0"),
    )
    op.create_check_constraint(
        "turns_photo_count", "turns", "photo_count BETWEEN 0 AND 4"
    )
    op.create_index(
        "ix_turns_conversation_id_started_at",
        "turns",
        ["conversation_id", "started_at"],
    )

    # --- backfill ---------------------------------------------------------
    op.execute("ALTER TABLE turns DISABLE TRIGGER turns_audit")
    op.execute("ALTER TABLE conversations DISABLE TRIGGER conversations_audit")
    op.execute("UPDATE turns SET photo_count = 1 WHERE photo_sent")
    op.execute(
        """
        INSERT INTO conversations
            (id, user_id, title, started_by, agent_id, created_at, updated_at,
             last_turn_at, seen_at)
        SELECT gen_random_uuid(), t.user_id, COALESCE(k.name, 'Outside agent'),
               'external_agent', t.agent_id, min(t.started_at), max(t.started_at),
               max(t.started_at), max(t.started_at)
        FROM turns t
        LEFT JOIN api_keys k
               ON k.user_id = t.user_id AND k.id::text = t.agent_id
        WHERE t.agent_id IS NOT NULL AND t.agent_id <> 'koach'
        GROUP BY t.user_id, t.agent_id, k.name
        """
    )
    op.execute(
        """
        INSERT INTO conversations
            (id, user_id, title, started_by, created_at, updated_at,
             last_turn_at, seen_at)
        SELECT gen_random_uuid(), user_id, 'Koach', 'person', min(started_at),
               max(started_at), max(started_at), max(started_at)
        FROM turns
        WHERE agent_id IS NULL OR agent_id = 'koach'
        GROUP BY user_id
        """
    )
    op.execute(
        """
        UPDATE turns t SET conversation_id = c.id
        FROM conversations c
        WHERE c.user_id = t.user_id AND t.conversation_id IS NULL
          AND ((c.started_by = 'external_agent' AND c.agent_id = t.agent_id)
               OR (c.started_by = 'person'
                   AND (t.agent_id IS NULL OR t.agent_id = 'koach')))
        """
    )
    op.execute("ALTER TABLE conversations ENABLE TRIGGER conversations_audit")
    op.execute("ALTER TABLE turns ENABLE TRIGGER turns_audit")

    # --- keeping it current -----------------------------------------------
    # The release before T81 names no conversation: file its Turns as the
    # backfill did. T84 drops this with the NOT NULL.
    op.execute(
        """
        CREATE FUNCTION turns_file_in_conversation() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            IF NEW.photo_sent AND NEW.photo_count = 0 THEN
                NEW.photo_count := 1;
            END IF;
            IF NEW.conversation_id IS NOT NULL THEN
                RETURN NEW;
            END IF;
            IF NEW.reply_to IS NOT NULL THEN
                SELECT conversation_id INTO NEW.conversation_id
                FROM turns WHERE id = NEW.reply_to AND user_id = NEW.user_id;
            ELSIF NEW.agent_id IS NOT NULL AND NEW.agent_id <> 'koach' THEN
                SELECT id INTO NEW.conversation_id FROM conversations
                WHERE user_id = NEW.user_id AND agent_id = NEW.agent_id
                  AND started_by = 'external_agent' AND deleted_at IS NULL;
            ELSE
                SELECT id INTO NEW.conversation_id FROM conversations
                WHERE user_id = NEW.user_id AND started_by = 'person'
                  AND deleted_at IS NULL AND archived_at IS NULL
                ORDER BY last_turn_at DESC NULLS LAST LIMIT 1;
            END IF;
            IF NEW.conversation_id IS NULL THEN
                NEW.conversation_id := gen_random_uuid();
                IF NEW.agent_id IS NOT NULL AND NEW.agent_id <> 'koach' THEN
                    INSERT INTO conversations
                        (id, user_id, title, started_by, agent_id)
                    SELECT NEW.conversation_id, NEW.user_id,
                           COALESCE(k.name, 'Outside agent'), 'external_agent',
                           NEW.agent_id
                    FROM (SELECT 1) AS one
                    LEFT JOIN api_keys k
                           ON k.user_id = NEW.user_id AND k.id::text = NEW.agent_id;
                ELSE
                    INSERT INTO conversations (id, user_id, title, started_by)
                    VALUES (NEW.conversation_id, NEW.user_id, 'Koach', 'person');
                END IF;
            END IF;
            RETURN NEW;
        END $$
        """
    )
    op.execute(
        "CREATE TRIGGER turns_file_in_conversation BEFORE INSERT ON turns"
        " FOR EACH ROW EXECUTE FUNCTION turns_file_in_conversation()"
    )
    # The conversation's newest Turn, in the Turn's own transaction (1.5).
    op.execute(
        """
        CREATE FUNCTION turns_touch_conversation() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            UPDATE conversations
            SET last_turn_at = GREATEST(last_turn_at, NEW.started_at),
                updated_at = GREATEST(updated_at, NEW.started_at)
            WHERE id = NEW.conversation_id;
            RETURN NULL;
        END $$
        """
    )
    op.execute(
        "CREATE TRIGGER turns_touch_conversation AFTER INSERT ON turns"
        " FOR EACH ROW EXECUTE FUNCTION turns_touch_conversation()"
    )

    op.execute("REVOKE UPDATE, DELETE, TRUNCATE ON conversations FROM koach_app")
    op.execute(
        "GRANT UPDATE (title, archived_at, seen_at, updated_at, last_turn_at)"
        " ON conversations TO koach_app"
    )


def downgrade() -> None:
    """Migrations are forward-only (constitution 6.5)."""
    raise NotImplementedError("Koach migrations are forward-only")
