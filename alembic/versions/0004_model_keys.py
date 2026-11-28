"""Model keys: each User's OpenRouter key (T19a, ADR 0007).

Revision ID: 0004
Revises: 0003
Create Date: 2026-11-28

Additive only: the release still running between migrate and deploy reads and
writes neither table, and no existing table or function changes.

`model_keys` is User data, made with `create_user_table`: one live key per
User (a partial unique index), its source, its last four characters, and for
a provisioned key OpenRouter's hash and spend limit. It never holds the key,
so the audit log never does either. The Fernet ciphertext lives in
`model_key_secrets`, one row per live key, keyed by the `model_keys` row and
removed with it by cascade, so Delete all my data removes both.

Grants: new tables get `koach_app`'s default SELECT, INSERT, UPDATE, DELETE.
A key is removed by soft-deleting its `model_keys` row, so `koach_app` may
update only `deleted_at` there and loses DELETE. A secret is inserted and
deleted, never changed, so it loses UPDATE there. Neither table can be
truncated by it.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op
from koach.migrations import create_user_table

revision: str = "0004"
down_revision: str | Sequence[str] | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create model_keys and model_key_secrets, with koach_app's grants."""
    create_user_table(
        "model_keys",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("hint", sa.Text(), nullable=False),
        sa.Column("openrouter_hash", sa.Text(), nullable=True),
        sa.Column("limit_usd", sa.Numeric(10, 2), nullable=True),
        sa.Column("limit_reset", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_check_constraint(
        "model_keys_source",
        "model_keys",
        "(source = 'own' AND openrouter_hash IS NULL AND limit_usd IS NULL "
        "AND limit_reset IS NULL) OR "
        "(source = 'provisioned' AND openrouter_hash IS NOT NULL "
        "AND limit_usd >= 0)",
    )
    op.create_check_constraint(
        "model_keys_limit_reset",
        "model_keys",
        "limit_reset IS NULL OR limit_reset IN ('daily', 'weekly', 'monthly')",
    )
    op.create_check_constraint("model_keys_hint", "model_keys", "char_length(hint) = 4")
    # One live key per User; a removed key never blocks the next (U7).
    op.create_index(
        "uq_model_keys_user_id",
        "model_keys",
        ["user_id"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    op.create_table(
        "model_key_secrets",
        sa.Column(
            "model_key_id",
            sa.Uuid(),
            sa.ForeignKey("model_keys.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("ciphertext", sa.Text(), nullable=False),
    )

    op.execute("REVOKE UPDATE, DELETE, TRUNCATE ON model_keys FROM koach_app")
    op.execute("GRANT UPDATE (deleted_at) ON model_keys TO koach_app")
    op.execute("REVOKE UPDATE, TRUNCATE ON model_key_secrets FROM koach_app")


def downgrade() -> None:
    """Migrations are forward-only (constitution 6.5)."""
    raise NotImplementedError("Koach migrations are forward-only")
