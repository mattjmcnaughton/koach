"""Offers over MCP: an offer's input digest (T59, R3 TDD 6.4, ADR 0012).

Revision ID: 0024
Revises: 0023
Create Date: 2026-11-29

Provisional number: the merge queue renumbers it if another migration lands
first. Additive only. The release still running between migrate and deploy
never sets the column, so its offers keep `NULL`, which no lookup matches.

- `offers.input_digest`: the SHA-256 of an external agent's call, its canonical
  tool name and input, so a retried call returns the open offer it made instead
  of drafting another (6.4). `NULL` for the built-in agent's offers.
- `ix_offers_open_by_agent`: an agent's open offers, for that lookup and for
  counting them against the cap of 20 (6.5).

Grants: unchanged. `koach_app` inserts the column with the row and never
updates it.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0024"
down_revision: str | Sequence[str] | None = "0023"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the digest and the index of each agent's open offers."""
    op.add_column("offers", sa.Column("input_digest", sa.Text(), nullable=True))
    op.create_index(
        "ix_offers_open_by_agent",
        "offers",
        ["user_id", "agent_id", "input_digest"],
        postgresql_where=sa.text("status = 'open' AND deleted_at IS NULL"),
    )


def downgrade() -> None:
    """Migrations are forward-only (constitution 6.5)."""
    raise NotImplementedError("Koach migrations are forward-only")
