"""OAuth for hosted apps: connections, authorize requests, sign-in's return (T57).

Revision ID: 0021
Revises: 0019
Create Date: 2026-11-29

Provisional number: T42 lands 0020 first, and the merge queue sets this one's
final number and `down_revision` when it lands (R3 TDD 5.1, ADR 0011).

Additive only, so the release still running between migrate and deploy reads
and writes none of it:

- `api_keys` gains a connection's columns, every one nullable and null for a
  key. A connection's `key_hash` is its current access token's SHA-256, and
  refresh rotates it, so `koach_app` may now update `key_hash` and the token
  columns too. A trigger keeps a key's `key_hash` fixed, as it was, and a
  connection's client fixed: only a connection's tokens rotate.
- `oauth_requests` is sign-in state, like `sign_in_starts`: it holds the
  client's metadata and the browser binding, never health data, so it is not
  a User-data table and has no audit trigger. Its `user_id` (the person who
  answered) and `api_key_id` (the connection the code created) cascade, so
  Delete all my data removes a User's requests with the User. `koach_app`
  keeps its default grants: requests are inserted, answered, redeemed and
  pruned.
- `sign_in_starts.return_to` is where the callback lands, limited by the
  service to `/connect/{uuid}`.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0021"
down_revision: str | Sequence[str] | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_DIGEST = "'^[0-9a-f]{64}$'"


def upgrade() -> None:
    """Add connections to api_keys, create oauth_requests, add return_to."""
    for column in (
        sa.Column("client_id", sa.Text(), nullable=True),
        sa.Column("client_host", sa.Text(), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("refresh_digest", sa.Text(), nullable=True, unique=True),
        sa.Column("previous_refresh_digest", sa.Text(), nullable=True, unique=True),
        sa.Column("refresh_expires_at", sa.DateTime(timezone=True), nullable=True),
    ):
        op.add_column("api_keys", column)
    # A row is a key (no client, no token columns) or a connection (all of
    # them but the previous refresh token, which the first refresh sets).
    op.create_check_constraint(
        "api_keys_connection",
        "api_keys",
        "(client_id IS NULL) = (client_host IS NULL)"
        " AND (client_id IS NULL) = (expires_at IS NULL)"
        " AND (client_id IS NULL) = (refresh_digest IS NULL)"
        " AND (client_id IS NULL) = (refresh_expires_at IS NULL)"
        " AND (client_id IS NOT NULL OR previous_refresh_digest IS NULL)",
    )
    op.create_check_constraint(
        "api_keys_refresh_digest",
        "api_keys",
        f"refresh_digest ~ {_DIGEST} AND previous_refresh_digest ~ {_DIGEST}",
    )
    op.execute(
        """
        CREATE FUNCTION api_keys_fixed() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          IF NEW.client_id IS DISTINCT FROM OLD.client_id
             OR NEW.client_host IS DISTINCT FROM OLD.client_host
             OR (OLD.client_id IS NULL AND NEW.key_hash <> OLD.key_hash) THEN
            RAISE EXCEPTION 'permission denied: only a connection''s tokens rotate'
              USING ERRCODE = 'insufficient_privilege';
          END IF;
          RETURN NEW;
        END $$
        """
    )
    op.execute(
        "CREATE TRIGGER api_keys_fixed BEFORE UPDATE ON api_keys "
        "FOR EACH ROW EXECUTE FUNCTION api_keys_fixed()"
    )
    op.execute(
        "GRANT UPDATE (key_hash, expires_at, refresh_digest,"
        " previous_refresh_digest, refresh_expires_at) ON api_keys TO koach_app"
    )

    op.create_table(
        "oauth_requests",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("client_id", sa.Text(), nullable=False),
        sa.Column("client_name", sa.Text(), nullable=False),
        sa.Column("client_host", sa.Text(), nullable=False),
        sa.Column("redirect_uri", sa.Text(), nullable=False),
        sa.Column("loopback", sa.Boolean(), nullable=False),
        sa.Column("code_challenge", sa.Text(), nullable=False),
        sa.Column("state", sa.Text(), nullable=True),
        sa.Column("binding_digest", sa.Text(), nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("status", sa.Text(), nullable=False, server_default="pending"),
        # The connection's name, as the person chose it on approving.
        sa.Column("name", sa.Text(), nullable=True),
        sa.Column("answered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("code_digest", sa.Text(), nullable=True, unique=True),
        sa.Column("code_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("code_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "api_key_id",
            sa.Uuid(),
            sa.ForeignKey("api_keys.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_check_constraint(
        "oauth_requests_status",
        "oauth_requests",
        "status IN ('pending', 'approved', 'denied')"
        " AND (status = 'pending') = (user_id IS NULL)"
        " AND (status = 'approved') = (code_digest IS NOT NULL)",
    )
    op.create_check_constraint(
        "oauth_requests_digests",
        "oauth_requests",
        f"binding_digest ~ {_DIGEST} AND code_digest ~ {_DIGEST}",
    )
    # The hourly approval count per User (5.4).
    op.create_index(
        "ix_oauth_requests_user_answered", "oauth_requests", ["user_id", "answered_at"]
    )
    op.create_index("ix_oauth_requests_expires_at", "oauth_requests", ["expires_at"])

    op.add_column("sign_in_starts", sa.Column("return_to", sa.Text(), nullable=True))


def downgrade() -> None:
    """Migrations are forward-only (constitution 6.5)."""
    raise NotImplementedError("Koach migrations are forward-only")
