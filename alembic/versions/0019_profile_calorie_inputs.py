"""The rest of the profile: the calorie calculations' inputs (T44, R2 TDD 5.1).

Revision ID: 0019
Revises: 0018
Create Date: 2026-11-29

Provisional number: the merge queue sets the final one at landing.

Additive only: five nullable columns on `profiles`, so every existing profile
reads them as absent (constitution 1.1), and the release still running between
migrate and deploy neither reads nor writes them. `koach_app` already has
UPDATE on `profiles`, so no grant changes.

The `CHECK`s keep what the service refuses out of the table too: sex is female
or male (Q4 default, awaiting Matt), the activity level one of five (Q3
default), a height above 0 and below 300 cm, and a calorie aim from −2,000 to
2,000 kcal a day. A birth date before today depends on the profile's time zone,
so only the service checks it. Home location is not here: it comes with R4's
weather ADR (Q5 default).
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0019"
down_revision: str | Sequence[str] | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CHECKS = {
    "profiles_sex": "sex IN ('female', 'male')",
    "profiles_activity_level": (
        "activity_level IN ('sedentary', 'lightly_active', 'moderately_active',"
        " 'very_active', 'extra_active')"
    ),
    "profiles_height_cm": "height_cm > 0 AND height_cm < 300",
    "profiles_calorie_aim": "calorie_aim BETWEEN -2000 AND 2000",
}


def upgrade() -> None:
    """Add the five inputs, each with its `CHECK`."""
    op.add_column("profiles", sa.Column("birth_date", sa.Date(), nullable=True))
    op.add_column("profiles", sa.Column("sex", sa.Text(), nullable=True))
    op.add_column("profiles", sa.Column("height_cm", sa.Numeric(), nullable=True))
    op.add_column("profiles", sa.Column("activity_level", sa.Text(), nullable=True))
    op.add_column("profiles", sa.Column("calorie_aim", sa.Integer(), nullable=True))
    for name, condition in CHECKS.items():
        op.create_check_constraint(name, "profiles", condition)


def downgrade() -> None:
    """Migrations are forward-only (constitution 6.5)."""
    raise NotImplementedError("Koach migrations are forward-only")
