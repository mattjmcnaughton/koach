"""Sign-in: sign_ins, sign_in_starts, the R0 profile, and auditing users (T04).

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-28

Additive only: the release still running between migrate and deploy reads and
writes none of the new tables and never writes `users`, so the new trigger and
grants on `users` change nothing for it.

`users` is now audited. Its rows are keyed by `id`, not `user_id`, so it gets
its own trigger function: an insert or update appends an audit row as the
actor, who must be that User. Deleting a User is Delete all my data, which
removes the audit log with it, so deletes are not audited. `koach_app` may
update only `email`: a User's issuer and subject are fixed once created.

Grants: new tables get `koach_app`'s default SELECT, INSERT, UPDATE, DELETE.
Sign-ins and profiles are soft-deleted, so it loses DELETE on both (the cascade
from deleting a User runs as the table owner). Sign-in starts are inserted and
consumed, never updated, so it loses UPDATE there.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op
from koach.migrations import create_user_table

revision: str = "0002"
down_revision: str | Sequence[str] | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create the sign-in tables and the profile, and audit `users`."""
    create_user_table(
        "profiles",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("time_zone", sa.Text(), nullable=False),
        sa.Column("units", sa.Text(), nullable=False),
    )
    op.create_check_constraint(
        "profiles_units", "profiles", "units IN ('metric', 'us')"
    )
    # One live profile per User; two first sign-ins at once create one (D8).
    op.create_index(
        "uq_profiles_user_id",
        "profiles",
        ["user_id"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    create_user_table(
        "sign_ins",
        sa.Column("id", sa.Uuid(), primary_key=True),
        # A SHA-256 of a random token, never reused, so a full unique index.
        sa.Column("token_hash", sa.Text(), nullable=False, unique=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "last_used_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("id_token", sa.Text(), nullable=True),
    )

    op.create_table(
        "sign_in_starts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("state_hash", sa.Text(), nullable=False, unique=True),
        sa.Column("binding_hash", sa.Text(), nullable=False),
        sa.Column("nonce", sa.Text(), nullable=False),
        sa.Column("code_verifier", sa.Text(), nullable=False),
        sa.Column("time_zone", sa.Text(), nullable=False),
        sa.Column("units", sa.Text(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_sign_in_starts_expires_at", "sign_in_starts", ["expires_at"])

    op.execute(
        """
        CREATE FUNCTION koach_audit_users() RETURNS trigger
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp
        AS $$
        DECLARE
            actor uuid := NULLIF(current_setting('koach.user_id', true), '')::uuid;
            source text := NULLIF(current_setting('koach.source', true), '');
            interface text := NULLIF(current_setting('koach.interface', true), '');
        BEGIN
            IF actor IS NULL OR source IS NULL OR interface IS NULL THEN
                RAISE EXCEPTION 'koach: % on users without an actor', TG_OP
                    USING ERRCODE = 'insufficient_privilege';
            END IF;
            IF NEW.id IS DISTINCT FROM actor
                OR (TG_OP = 'UPDATE' AND OLD.id IS DISTINCT FROM NEW.id) THEN
                RAISE EXCEPTION 'koach: % on users for another User', TG_OP
                    USING ERRCODE = 'insufficient_privilege';
            END IF;
            INSERT INTO public.audit_log (
                user_id, table_name, operation, before, after,
                source, agent_id, interface, request_id, transaction_id
            ) VALUES (
                actor,
                TG_TABLE_NAME,
                TG_OP,
                CASE WHEN TG_OP = 'UPDATE' THEN to_jsonb(OLD) END,
                to_jsonb(NEW),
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
        "CREATE TRIGGER users_audit AFTER INSERT OR UPDATE ON users "
        "FOR EACH ROW EXECUTE FUNCTION koach_audit_users()"
    )

    op.execute("REVOKE UPDATE ON users FROM koach_app")
    op.execute("GRANT UPDATE (email) ON users TO koach_app")
    op.execute("REVOKE DELETE, TRUNCATE ON profiles, sign_ins FROM koach_app")
    op.execute("REVOKE UPDATE, TRUNCATE ON sign_in_starts FROM koach_app")


def downgrade() -> None:
    """Migrations are forward-only (constitution 6.5)."""
    raise NotImplementedError("Koach migrations are forward-only")
