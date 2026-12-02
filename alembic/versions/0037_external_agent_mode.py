"""Outside agents' own mode (T80, plan 1.6 and 4.1, ADR 0020).

Revision ID: 0037
Revises: 0036
Create Date: 2026-12-02

Expand only: `profiles.external_agent_mode` is NOT NULL with a default, so the
release still running between migrate and deploy, which neither reads nor
writes it, inserts profiles that take the default. Every existing profile
starts at `apply_directly`, the plan's default, whatever its `agent_mode`,
which stays the built-in agent's.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0037"
down_revision: str | Sequence[str] | None = "0036"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the column and its check."""
    op.add_column(
        "profiles",
        sa.Column(
            "external_agent_mode",
            sa.Text(),
            nullable=False,
            server_default="apply_directly",
        ),
    )
    op.create_check_constraint(
        "profiles_external_agent_mode",
        "profiles",
        "external_agent_mode IN ('read_only', 'ask_first', 'apply_directly')",
    )


def downgrade() -> None:
    """Migrations are forward-only (constitution 6.5)."""
    raise NotImplementedError("Koach migrations are forward-only")
