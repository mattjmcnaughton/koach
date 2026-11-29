"""A read's reply on its tool call, so later Turns replay it (TDD 5.7).

Revision ID: 0016
Revises: 0014
Create Date: 2026-11-29

Additive only: one nullable column. The release still running between migrate
and deploy never writes it, and its rows read as "no reply kept".

`tool_calls.reply` holds what a successful read returned to the model, capped
in size (a longer one is kept as a truncated string). Writes and failed calls
keep none. It is User data on a User-data table, so it is audited and Delete
all my data's cascade removes it. `koach_app` already has INSERT on the table
and no UPDATE, which stays so: a tool call is written once.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision: str = "0016"
down_revision: str | Sequence[str] | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add tool_calls.reply."""
    op.add_column("tool_calls", sa.Column("reply", JSONB(), nullable=True))


def downgrade() -> None:
    """Migrations are forward-only (constitution 6.5)."""
    raise NotImplementedError("Koach migrations are forward-only")
