"""Offers and Ask first (T40, TDD R2 6, ADR 0009).

Revision ID: 0019
Revises: 0018
Create Date: 2026-11-29

Provisional number: the merge queue sets the final one at landing.

Additive only. The release still running between migrate and deploy reads and
writes neither new table, never sets `ask_first` (the widened `CHECK` still
holds every value it writes), inserts tool calls without `offer_id`, and sets
no `koach.offer_id`, so the replaced audit function records `NULL` for it.

- `profiles.agent_mode` also takes `ask_first` (TDD R2 4).
- `offers`: one per agent Turn (`unique (turn_id)`), drafting while the Turn
  runs, then open, or dropped when the Turn fails (Q2 default). Applying and
  declining are conditional updates of `status`, so they happen once
  (constitution 3.4). User data, kept with the conversation (PRIV-9).
- `offer_writes`: each drafted write as its catalog tool and validated input,
  with the server's line, in order; written once.
- `tool_calls.offer_id`: the call that drafted into the offer.
- `audit_log.offer_id`: set while an offer is applied, so the rows its writes
  change name the offer as well as the agent (D24). `koach_audit()` is
  replaced with the same body plus that column.

Grants: `koach_app` keeps SELECT and INSERT on both tables and loses DELETE
and TRUNCATE; on `offers` it may UPDATE only the title (while drafting), the
status and what deciding sets. `offer_writes` is never updated.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op
from koach.migrations import create_user_table

revision: str = "0019"
down_revision: str | Sequence[str] | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Migration 0001's Delete all my data marker, unchanged.
_DELETING_USER_CASCADE = """
    OLD.user_id::text = NULLIF(current_setting('koach.deleting_user', true), '')
    AND NOT EXISTS (SELECT 1 FROM public.users WHERE id = OLD.user_id)
"""


def upgrade() -> None:
    """Widen the agent mode, add offers and their writes, and audit the offer."""
    op.drop_constraint("profiles_agent_mode", "profiles", type_="check")
    op.create_check_constraint(
        "profiles_agent_mode",
        "profiles",
        "agent_mode IN ('read_only', 'ask_first', 'apply_directly')",
    )

    create_user_table(
        "offers",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "turn_id",
            sa.Uuid(),
            sa.ForeignKey("turns.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("agent_id", sa.Text(), nullable=False),
        sa.Column("interface", sa.Text(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("refused_position", sa.Integer(), nullable=True),
        sa.Column("refused_code", sa.Text(), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("clock_timestamp()"),
        ),
    )
    op.create_check_constraint(
        "offers_status",
        "offers",
        "status IN ('drafting', 'open', 'applied', 'declined', 'refused', 'dropped')",
    )
    op.create_check_constraint(
        "offers_kind", "offers", "kind IN ('requested', 'suggestion')"
    )
    op.create_check_constraint(
        "offers_interface", "offers", "interface IN ('agent', 'mcp')"
    )
    op.create_check_constraint(
        "offers_title", "offers", "title IS NULL OR char_length(title) <= 80"
    )
    op.create_index(
        "uq_offers_turn_id",
        "offers",
        ["turn_id"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.create_index(
        "ix_offers_user_id_status", "offers", ["user_id", "status", "created_at"]
    )

    create_user_table(
        "offer_writes",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "offer_id",
            sa.Uuid(),
            sa.ForeignKey("offers.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("tool", sa.Text(), nullable=False),
        sa.Column("input", postgresql.JSONB(), nullable=False),
        sa.Column("created_id", sa.Uuid(), nullable=True),
        sa.Column("line", sa.Text(), nullable=False),
        sa.Column("noun", sa.Text(), nullable=False),
        sa.Column(
            "plan_item_ids",
            postgresql.ARRAY(sa.Uuid()),
            nullable=False,
            server_default=sa.text("'{}'"),
        ),
        sa.Column(
            "dates",
            postgresql.ARRAY(sa.Date()),
            nullable=False,
            server_default=sa.text("'{}'"),
        ),
    )
    op.create_check_constraint(
        "offer_writes_position", "offer_writes", "position BETWEEN 1 AND 50"
    )
    op.create_index(
        "uq_offer_writes_offer_id_position",
        "offer_writes",
        ["offer_id", "position"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    op.add_column(
        "tool_calls",
        sa.Column(
            "offer_id",
            sa.Uuid(),
            sa.ForeignKey("offers.id", ondelete="CASCADE"),
            nullable=True,
        ),
    )
    op.add_column("audit_log", sa.Column("offer_id", sa.Uuid(), nullable=True))

    op.execute(
        f"""
        CREATE OR REPLACE FUNCTION koach_audit() RETURNS trigger
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp
        AS $$
        DECLARE
            actor uuid := NULLIF(current_setting('koach.user_id', true), '')::uuid;
            source text := NULLIF(current_setting('koach.source', true), '');
            interface text := NULLIF(current_setting('koach.interface', true), '');
            before jsonb;
            after jsonb;
            owner uuid;
        BEGIN
            IF TG_OP = 'DELETE' THEN
                IF {_DELETING_USER_CASCADE} THEN
                    RETURN NULL;
                END IF;
                before := to_jsonb(OLD);
                owner := OLD.user_id;
            ELSIF TG_OP = 'UPDATE' THEN
                before := to_jsonb(OLD);
                after := to_jsonb(NEW);
                IF OLD.user_id IS DISTINCT FROM NEW.user_id THEN
                    RAISE EXCEPTION 'koach: % moved a row to another User',
                        TG_TABLE_NAME USING ERRCODE = 'insufficient_privilege';
                END IF;
                owner := NEW.user_id;
            ELSE
                after := to_jsonb(NEW);
                owner := NEW.user_id;
            END IF;
            IF actor IS NULL OR source IS NULL OR interface IS NULL THEN
                RAISE EXCEPTION 'koach: % on % without an actor', TG_OP, TG_TABLE_NAME
                    USING ERRCODE = 'insufficient_privilege';
            END IF;
            IF owner IS DISTINCT FROM actor THEN
                RAISE EXCEPTION 'koach: % on % for another User', TG_OP, TG_TABLE_NAME
                    USING ERRCODE = 'insufficient_privilege';
            END IF;
            INSERT INTO public.audit_log (
                user_id, table_name, operation, before, after,
                source, agent_id, interface, request_id, transaction_id, offer_id
            ) VALUES (
                actor,
                TG_TABLE_NAME,
                TG_OP,
                before,
                after,
                source,
                NULLIF(current_setting('koach.agent_id', true), ''),
                interface,
                NULLIF(current_setting('koach.request_id', true), ''),
                txid_current(),
                NULLIF(current_setting('koach.offer_id', true), '')::uuid
            );
            RETURN NULL;
        END;
        $$
        """
    )

    for table in ("offers", "offer_writes"):
        op.execute(f"REVOKE UPDATE, DELETE, TRUNCATE ON {table} FROM koach_app")
    op.execute(
        "GRANT UPDATE (title, status, refused_position, refused_code, decided_at)"
        " ON offers TO koach_app"
    )


def downgrade() -> None:
    """Migrations are forward-only (constitution 6.5)."""
    raise NotImplementedError("Koach migrations are forward-only")
