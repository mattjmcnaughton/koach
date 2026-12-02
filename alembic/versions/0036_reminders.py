"""Reminders: push devices, reminder sends and the two times (T79, plan 1.7).

Revision ID: 0036
Revises: 0035
Create Date: 2026-12-02

Expand only: the release still running between migrate and deploy reads and
writes none of it, and the profile's new columns are nullable (off).

- `profiles.workout_reminder_at`, `profiles.logging_reminder_at`: local times
  in the profile's zone; null is off, every profile's start (plan decision).
- `push_devices`: one row per Web Push subscription, as Aleph's `devices`. Not
  created with `create_user_table`: the endpoint and keys are capabilities,
  like a Sign-in's token, so no audit trigger copies them into `audit_log`,
  and an endpoint registered again by another User moves to them. It cascades
  with the User, so Delete all my data removes it.
- `reminder_sends`: the claim, keyed by User, kind and local date, inserted
  before a reminder is worked out, so each goes at most once a day across
  ticks and machines. koach_app may set only `outcome`, and never deletes one.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0036"
down_revision: str | Sequence[str] | None = "0035"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the profile times and the two tables, with their checks and grants."""
    for column in ("workout_reminder_at", "logging_reminder_at"):
        op.add_column("profiles", sa.Column(column, sa.Time(), nullable=True))

    op.create_table(
        "push_devices",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("endpoint", sa.Text(), nullable=False, unique=True),
        sa.Column("p256dh", sa.Text(), nullable=False),
        sa.Column("auth", sa.Text(), nullable=False),
        sa.Column("user_agent", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "last_seen_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_push_devices_user_id", "push_devices", ["user_id"])

    op.create_table(
        "reminder_sends",
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("kind", sa.Text(), primary_key=True),
        sa.Column("local_date", sa.Date(), primary_key=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("outcome", sa.Text(), nullable=True),
    )
    op.create_check_constraint(
        "reminder_sends_kind", "reminder_sends", "kind IN ('workout', 'logging')"
    )
    op.create_check_constraint(
        "reminder_sends_outcome",
        "reminder_sends",
        "outcome IS NULL OR outcome IN ('delivered', 'gone', 'error', 'disabled',"
        " 'nothing_due')",
    )
    op.execute("REVOKE UPDATE, DELETE, TRUNCATE ON reminder_sends FROM koach_app")
    op.execute("GRANT UPDATE (outcome) ON reminder_sends TO koach_app")
    op.execute("REVOKE TRUNCATE ON push_devices FROM koach_app")


def downgrade() -> None:
    """Migrations are forward-only (constitution 6.5)."""
    raise NotImplementedError("Koach migrations are forward-only")
