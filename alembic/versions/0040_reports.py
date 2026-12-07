"""Reports (issue #34, ADR 0022): the person's one-line notes about Koach.

Revision ID: 0040
Revises: 0039
Create Date: 2026-12-07

Expand only: the release still running between migrate and deploy never reads
`reports`. A filed report is never changed, so koach_app may only insert and
read it; Delete all my data removes it through the User's cascade.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op
from koach.migrations import create_user_table

revision: str = "0040"
down_revision: str | Sequence[str] | None = "0039"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create `reports`, insert and read only for koach_app."""
    create_user_table(
        "reports",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("screen", sa.Text(), nullable=False),
        sa.Column("route", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_check_constraint(
        "reports_note_length", "reports", "char_length(note) BETWEEN 1 AND 280"
    )
    op.execute("REVOKE UPDATE, DELETE, TRUNCATE ON reports FROM koach_app")


def downgrade() -> None:
    """Migrations are forward-only (constitution 6.5)."""
    raise NotImplementedError("Koach migrations are forward-only")
