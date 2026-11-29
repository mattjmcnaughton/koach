"""An offer closed because its agent was disconnected (T60, R3 TDD 9, Q10).

Revision ID: 0027
Revises: 0026
Create Date: 2026-11-29

Provisional number: the merge queue renumbers it if another migration lands
first. Additive only. The release still running between migrate and deploy
never sets the column, so a revoke in that window closes offers that read
Not now; the backfill below covers those closed before it.

- `offers.disconnected`: set with `declined` when revoking a key or
  connection closes its open offers, so the card reads "Closed: <name> was
  disconnected" rather than the person's Not now. Backfilled for offers
  already closed that way, which were declined at the revoke's own `now()`.

Grants: `koach_app` may also UPDATE the column, as it does what deciding sets.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0027"
down_revision: str | Sequence[str] | None = "0026"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the column, mark offers a revoke already closed, and grant it."""
    op.add_column(
        "offers",
        sa.Column(
            "disconnected", sa.Boolean(), nullable=False, server_default=sa.false()
        ),
    )
    op.execute(
        """
        UPDATE offers SET disconnected = true
        FROM api_keys
        WHERE api_keys.user_id = offers.user_id
          AND api_keys.id::text = offers.agent_id
          AND offers.status = 'declined'
          AND offers.decided_at = api_keys.revoked_at
        """
    )
    op.execute("GRANT UPDATE (disconnected) ON offers TO koach_app")


def downgrade() -> None:
    """Migrations are forward-only (constitution 6.5)."""
    raise NotImplementedError("Koach migrations are forward-only")
