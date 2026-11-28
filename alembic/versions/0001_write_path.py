"""The write path: users, the audit log and its triggers (ADR 0005).

Revision ID: 0001
Revises:
Create Date: 2026-11-28

Additive only: the release still running between migrate and deploy reads and
writes none of these tables.

Each service operation sets its actor with `set_config(..., true)` (`SET LOCAL`):
`koach.user_id`, `koach.source`, `koach.agent_id`, `koach.interface` and
`koach.request_id`. `koach_audit()` appends one `audit_log` row per row written
and rejects a write with no actor, or for a row that is not the actor's.

The actor check catches a write that forgot its actor; it is not a boundary
between Users, since any `koach_app` session can set `koach.user_id`. Keeping
Users apart is the job of the credential-derived actor and the repositories.

Only Postgres writes `audit_log`: `koach_audit()` runs as the migrating owner
(`SECURITY DEFINER`), and `koach_app` loses INSERT, UPDATE, DELETE and TRUNCATE
on it, so it can neither forge nor change audit rows. A trigger rejects UPDATE,
DELETE and TRUNCATE for every other role too. The one exception is Delete all
my data: with `koach.deleting_user` set to a User's ID, the `ON DELETE CASCADE`
from deleting that User's row removes their rows and audit rows unaudited. The
marker guards itself: it acts only on that User's rows and only once the User
row is gone, so it never allows more than deleting the User row does.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# The Delete all my data marker: inside a DELETE row trigger, true when the row
# belongs to the User the marker names and that User's row is already gone,
# which only the cascade from deleting it can bring about. (Trigger depth would
# not tell: a cascade fires the child table's AFTER triggers at depth 1.)
_DELETING_USER_CASCADE = """
    OLD.user_id::text = NULLIF(current_setting('koach.deleting_user', true), '')
    AND NOT EXISTS (SELECT 1 FROM public.users WHERE id = OLD.user_id)
"""


def upgrade() -> None:
    """Create users, audit_log, the audit trigger function and the audit guard."""
    op.create_table(
        "users",
        sa.Column(
            "id",
            sa.Uuid(),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("issuer", sa.Text(), nullable=False),
        sa.Column("subject", sa.Text(), nullable=False),
        sa.Column("email", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint("issuer", "subject"),
    )

    op.create_table(
        "audit_log",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), primary_key=True),
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("table_name", sa.Text(), nullable=False),
        sa.Column("operation", sa.Text(), nullable=False),
        sa.Column("before", postgresql.JSONB(), nullable=True),
        sa.Column("after", postgresql.JSONB(), nullable=True),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("agent_id", sa.Text(), nullable=True),
        sa.Column("interface", sa.Text(), nullable=False),
        sa.Column("request_id", sa.Text(), nullable=True),
        sa.Column("transaction_id", sa.BigInteger(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "operation IN ('INSERT', 'UPDATE', 'DELETE')", name="audit_log_operation"
        ),
        sa.CheckConstraint(
            "source IN ('person', 'agent', 'device')", name="audit_log_source"
        ),
        sa.CheckConstraint(
            "(source = 'agent') = (agent_id IS NOT NULL)", name="audit_log_agent_id"
        ),
        sa.CheckConstraint(
            "interface IN ('web', 'agent', 'mcp')", name="audit_log_interface"
        ),
    )
    op.create_index("ix_audit_log_user_id", "audit_log", ["user_id"])
    op.create_index("ix_audit_log_transaction_id", "audit_log", ["transaction_id"])

    op.execute(
        f"""
        CREATE FUNCTION koach_audit() RETURNS trigger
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
                source, agent_id, interface, request_id, transaction_id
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
                txid_current()
            );
            RETURN NULL;
        END;
        $$
        """
    )

    op.execute(
        f"""
        CREATE FUNCTION koach_audit_log_guard() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_LEVEL = 'ROW' AND TG_OP = 'DELETE' THEN
                IF {_DELETING_USER_CASCADE} THEN
                    RETURN OLD;
                END IF;
            END IF;
            RAISE EXCEPTION 'koach: audit_log is append-only (% rejected)', TG_OP
                USING ERRCODE = 'insufficient_privilege';
        END;
        $$
        """
    )
    op.execute(
        "CREATE TRIGGER audit_log_append_only BEFORE UPDATE OR DELETE ON audit_log "
        "FOR EACH ROW EXECUTE FUNCTION koach_audit_log_guard()"
    )
    op.execute(
        "CREATE TRIGGER audit_log_no_truncate BEFORE TRUNCATE ON audit_log "
        "FOR EACH STATEMENT EXECUTE FUNCTION koach_audit_log_guard()"
    )

    # The runtime role must exist (docs/technical/box-operations.md); a missing
    # role fails the migration instead of leaving the audit log writable.
    op.execute("REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON audit_log FROM koach_app")


def downgrade() -> None:
    """Migrations are forward-only (constitution 6.5)."""
    raise NotImplementedError("Koach migrations are forward-only")
