"""API keys for external agents through MCP (T21, D15, TDD 8a).

Revision ID: 0010
Revises: 0009
Create Date: 2026-11-29

Additive only: the release still running between migrate and deploy reads and
writes neither the new table nor the new sequence, and no existing table,
function or grant changes.

`api_keys` is User data, made with `create_user_table`, so it is audited and
Delete all my data removes it by cascade. It holds a key's name and the SHA-256
of the key, never the key itself, so the audit log never holds one either.

`external_tool_call_positions` numbers an external agent's tool calls. Every
MCP call is saved on its key's Turn for that hour, and calls arrive at once,
so a position counted from the Turn's rows could be taken twice; a sequence
cannot hand out the same number twice, across machines too (constitution 3.4).
It holds no User data, so Delete all my data has nothing to remove from it.

Grants: new tables get `koach_app`'s default SELECT, INSERT, UPDATE, DELETE,
and new sequences USAGE, SELECT. A key's name and hash never change, and a
revoked key stays revoked, so `koach_app` may update only `last_used_at` and
`revoked_at`, and loses DELETE and TRUNCATE; the cascade from `users` still
removes the rows.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op
from koach.migrations import create_user_table

revision: str = "0010"
down_revision: str | Sequence[str] | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create api_keys and the external tool-call sequence, with koach_app's grants."""
    create_user_table(
        "api_keys",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.Text(), nullable=False),
        # A SHA-256 of a random key, never reused, so a full unique index.
        sa.Column("key_hash", sa.Text(), nullable=False, unique=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_check_constraint(
        "api_keys_name", "api_keys", "char_length(name) BETWEEN 1 AND 60"
    )
    op.create_check_constraint(
        "api_keys_key_hash", "api_keys", "key_hash ~ '^[0-9a-f]{64}$'"
    )
    op.execute("CREATE SEQUENCE external_tool_call_positions AS integer")

    op.execute("REVOKE UPDATE, DELETE, TRUNCATE ON api_keys FROM koach_app")
    op.execute("GRANT UPDATE (last_used_at, revoked_at) ON api_keys TO koach_app")


def downgrade() -> None:
    """Migrations are forward-only (constitution 6.5)."""
    raise NotImplementedError("Koach migrations are forward-only")
