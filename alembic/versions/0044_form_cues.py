"""Form cues: a person's own cues on an exercise.

Revision ID: 0044
Revises: 0041
Create Date: 2026-12-08

Expand only. `exercises.form_cues` is nullable and starts null for every row,
which reads as Koach's cues for the exercise (`seeds.form_cues`); the release
still running neither reads nor writes it. koach_app may update it, alongside
the columns 0016 granted.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0044"
down_revision: str | Sequence[str] | None = "0041"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add `exercises.form_cues` and let koach_app update it."""
    op.add_column("exercises", sa.Column("form_cues", sa.ARRAY(sa.Text())))
    op.execute("GRANT UPDATE (form_cues) ON exercises TO koach_app")


def downgrade() -> None:
    """Migrations are forward-only (constitution 6.5)."""
    raise NotImplementedError("Koach migrations are forward-only")
