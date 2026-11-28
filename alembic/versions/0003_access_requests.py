"""Access requests: emails left on the sign-in page (Request access).

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-28

Additive: no earlier release reads or writes `access_requests`. An access request
is not a User and admits no one; the operator reads them with
`python -m koach.access_requests` and adds an address to SIGN_UP_ALLOWLIST.
koach_app only adds requests and counts the last hour's (the spam cap), so it
loses UPDATE, DELETE and TRUNCATE.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0003"
down_revision: str | Sequence[str] | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "access_requests",
        sa.Column(
            "id",
            sa.Uuid(),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        # Lowercased by the API; one row per address.
        sa.Column("email", sa.Text(), nullable=False, unique=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_access_requests_created_at", "access_requests", ["created_at"])
    op.execute("REVOKE UPDATE, DELETE, TRUNCATE ON access_requests FROM koach_app")


def downgrade() -> None:
    """Migrations are forward-only (constitution 6.5)."""
    raise NotImplementedError("Koach migrations are forward-only")
