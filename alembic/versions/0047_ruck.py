"""The Ruck exercise.

Revision ID: 0047
Revises: 0046
Create Date: 2027-01-01

Data only: every User gets the seeded **Ruck** exercise (total load, measured
by distance), so a ruck's one set holds the pack weight, the time and,
optionally, the distance, as a run segment holds its time and distance (T73).
`ON CONFLICT DO NOTHING` skips a User who already has one named Ruck or seeded
`ruck`. The release still running between migrate and deploy reads it as one
more exercise in the library.
"""

from collections.abc import Sequence
from uuid import uuid4

import sqlalchemy as sa

from alembic import op
from koach.seeds.exercises import SEED_EXERCISES, seed_unit

revision: str = "0047"
down_revision: str | Sequence[str] | None = "0046"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Give every User the Ruck exercise in their units, as their own write."""
    (ruck,) = [seed for seed in SEED_EXERCISES if seed.seed_key == "ruck"]
    connection = op.get_bind()
    users = connection.execute(
        sa.text(
            "SELECT u.id, coalesce(p.units, 'us') FROM users u"
            " LEFT JOIN profiles p ON p.user_id = u.id AND p.deleted_at IS NULL"
        )
    ).all()
    for user_id, units in users:
        # The audit trigger needs an actor; the User is their own (ADR 0005).
        connection.execute(
            sa.text(
                "SELECT set_config('koach.user_id', :u, true),"
                " set_config('koach.source', 'person', true),"
                " set_config('koach.agent_id', '', true),"
                " set_config('koach.interface', 'web', true),"
                " set_config('koach.request_id', 'migration-0047', true)"
            ),
            {"u": str(user_id)},
        )
        connection.execute(
            sa.text(
                "INSERT INTO exercises"
                " (id, user_id, name, load_convention, unit, measured_by, seed_key)"
                " VALUES (:id, :user_id, :name, :load_convention, :unit,"
                " :measured_by, :seed_key)"
                " ON CONFLICT DO NOTHING"
            ),
            {
                "id": uuid4(),
                "user_id": user_id,
                "name": ruck.name,
                "load_convention": ruck.load_convention,
                "unit": seed_unit(units),
                "measured_by": ruck.measured_by,
                "seed_key": ruck.seed_key,
            },
        )


def downgrade() -> None:
    """Migrations are forward-only (constitution 6.5)."""
    raise NotImplementedError("Koach migrations are forward-only")
