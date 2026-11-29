"""Instructions and skills: the text the person writes for agents (T30, TDD 8b).

Revision ID: 0012
Revises: 0010
Create Date: 2026-11-29

Additive only: the release still running between migrate and deploy reads and
writes neither new table, and no existing table or function changes.

- `agent_instructions` is one row per User, keyed by `user_id`, created by the
  person's first save; a User without one has empty Instructions at revision 0.
  `deleted_at` is never set: emptying the text is how the person clears it.
- `agent_skills` are named instructions. A live skill's name is unique per User
  ignoring case, so two saves of one name at once cannot both succeed
  (constitution 3.4); a deleted skill frees its name.
- Each row carries a `revision` that every change raises, so an edit made from
  an older revision is refused instead of overwriting a newer one.
- The length limits of TDD 8b are checks here too, behind the API's own.

Both are User data, made with `create_user_table`: audited, and removed by Delete
all my data's cascade.

Grants: only the person writes these, and never deletes a row (skills are
soft-deleted), so `koach_app` loses DELETE and TRUNCATE on both and may update
only the text a person edits, its revision and the time or mark that goes with
it. The cascade from `users` runs as the table owner.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op
from koach.migrations import create_user_table

revision: str = "0012"
down_revision: str | Sequence[str] | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _revision() -> sa.Column:
    return sa.Column("revision", sa.Integer(), nullable=False, server_default="0")


def _now(name: str) -> sa.Column:
    return sa.Column(
        name, sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    )


def upgrade() -> None:
    """Create agent_instructions and agent_skills, with koach_app's grants."""
    create_user_table(
        "agent_instructions",
        sa.Column("text", sa.Text(), nullable=False, server_default=""),
        _revision(),
        _now("updated_at"),
    )
    op.create_primary_key("pk_agent_instructions", "agent_instructions", ["user_id"])
    op.create_check_constraint(
        "agent_instructions_text", "agent_instructions", "char_length(text) <= 20000"
    )

    create_user_table(
        "agent_skills",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("when_to_use", sa.Text(), nullable=False),
        sa.Column("instructions", sa.Text(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default="true"),
        _revision(),
        _now("created_at"),
    )
    op.create_check_constraint(
        "agent_skills_name",
        "agent_skills",
        "btrim(name) <> '' AND char_length(name) <= 60",
    )
    op.create_check_constraint(
        "agent_skills_when_to_use",
        "agent_skills",
        "btrim(when_to_use) <> '' AND char_length(when_to_use) <= 300",
    )
    op.create_check_constraint(
        "agent_skills_instructions",
        "agent_skills",
        "char_length(instructions) <= 20000",
    )
    op.create_index(
        "uq_agent_skills_name",
        "agent_skills",
        ["user_id", sa.text("lower(name)")],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    op.execute(
        "REVOKE UPDATE, DELETE, TRUNCATE ON agent_instructions, agent_skills"
        " FROM koach_app"
    )
    op.execute(
        "GRANT UPDATE (text, revision, updated_at) ON agent_instructions TO koach_app"
    )
    op.execute(
        "GRANT UPDATE (name, when_to_use, instructions, enabled, revision,"
        " deleted_at) ON agent_skills TO koach_app"
    )


def downgrade() -> None:
    """Migrations are forward-only (constitution 6.5)."""
    raise NotImplementedError("Koach migrations are forward-only")
