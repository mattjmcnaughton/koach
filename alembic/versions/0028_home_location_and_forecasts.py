"""Home location on the profile, and the forecast cache (T63, R4 TDD 6, ADR 0013).

Revision ID: 0028
Revises: 0027
Create Date: 2026-11-29

Provisional number: the merge queue renumbers it if another migration lands
first. Additive only, so the release still running between migrate and deploy
neither reads nor writes any of it:

- `profiles` gains the home location (D42): the provider's place ID, its name
  and area, and its coordinates rounded to 0.01°. All five are null together
  or set together (`profiles_home_place`). `koach_app` already has UPDATE on
  `profiles`; they are audited with the rest of the row, and Delete all my
  data removes them with it.
- `weather_forecasts` caches one forecast per place and time zone for 3 hours
  (6.4). A model cell's forecast is no one's data: no `user_id`, no audit
  trigger, and two Users in one city share a row, keyed by the rounded
  coordinates and the time zone. `koach_app` keeps its default grants: rows
  are inserted and refreshed here, and pruned by R4's hourly job (T64).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0028"
down_revision: str | Sequence[str] | None = "0027"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

HOME = (
    "home_place_id",
    "home_place_name",
    "home_place_area",
    "home_latitude",
    "home_longitude",
)


def upgrade() -> None:
    """Add the home location's columns and check, and create the cache."""
    op.add_column("profiles", sa.Column("home_place_id", sa.BigInteger()))
    op.add_column("profiles", sa.Column("home_place_name", sa.Text()))
    op.add_column("profiles", sa.Column("home_place_area", sa.Text()))
    op.add_column("profiles", sa.Column("home_latitude", sa.Numeric(5, 2)))
    op.add_column("profiles", sa.Column("home_longitude", sa.Numeric(6, 2)))
    op.create_check_constraint(
        "profiles_home_place",
        "profiles",
        "("
        + " AND ".join(f"{c} IS NULL" for c in HOME)
        + ") OR ("
        + " AND ".join(f"{c} IS NOT NULL" for c in HOME)
        + " AND home_latitude BETWEEN -90 AND 90"
        + " AND home_longitude BETWEEN -180 AND 180)",
    )

    op.create_table(
        "weather_forecasts",
        sa.Column("latitude", sa.Numeric(5, 2), primary_key=True),
        sa.Column("longitude", sa.Numeric(6, 2), primary_key=True),
        sa.Column("time_zone", sa.Text(), primary_key=True),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("forecast", postgresql.JSONB(), nullable=False),
    )


def downgrade() -> None:
    """Migrations are forward-only (constitution 6.5)."""
    raise NotImplementedError("Koach migrations are forward-only")
