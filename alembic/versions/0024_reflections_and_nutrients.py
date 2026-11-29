"""Reflections and the four extra nutrients (T45, TDD R2 5.3).

Revision ID: 0024
Revises: 0022
Create Date: 2026-11-29

Provisional number: main is at 0022 and T57 takes 0023, so the merge queue
renumbers this and its `down_revision` when it lands.

Additive only. The release still running between migrate and deploy never
writes a reflection, so the widened `entries_kind` still holds every kind it
writes; it inserts meals and portions without the new columns, which are
nullable, and widened `CHECK`s accept every row it writes.

- `reflections`: the child of `entries` for a reflection, keyed by the entry's
  ID and following its User and date, as `measurements` does. Five ratings,
  each 1 to 5 or absent, a note of any length, and the ratings an agent
  estimated (D10). Made with `create_user_table`, so Delete all my data's
  cascade removes it.
- `meals`, `portions` and `usual_meal_portions` gain `fibre_g`, `sugar_g`,
  `saturated_fat_g` and `sodium_mg` (FOOD-2), zero or more, each estimable.
- `habits.nutrient` also takes the four.

Grants: `koach_app` keeps SELECT and INSERT on `reflections`, loses DELETE and
TRUNCATE, and may UPDATE only the ratings, the note, the marks and
`deleted_at`; a reflection's date follows its entry through the foreign key,
whose cascade runs as the table owner. It may UPDATE the new nutrient columns
on the three food tables, as it may the others.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op
from koach.migrations import create_user_table

revision: str = "0024"
down_revision: str | Sequence[str] | None = "0022"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_RATINGS = ("energy", "mood", "soreness", "stress", "sleep_quality")
_OLD_NUTRIENTS = ("calories", "protein", "carbs", "fat")
_NEW_NUTRIENTS = ("fibre_g", "sugar_g", "saturated_fat_g", "sodium_mg")
_NUTRIENTS = (*_OLD_NUTRIENTS, *_NEW_NUTRIENTS)


def _array(columns: Sequence[str]) -> str:
    names = ", ".join(f"'{column}'" for column in columns)
    return f"ARRAY[{names}]::text[]"


def upgrade() -> None:
    """Add reflections, the four nutrients, and widen the checks that list them."""
    op.drop_constraint("entries_kind", "entries", type_="check")
    op.create_check_constraint(
        "entries_kind",
        "entries",
        "kind IN ('training_session', 'meal', 'drink', 'measurement', 'reflection')",
    )

    create_user_table(
        "reflections",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("local_date", sa.Date(), nullable=False),
        *(sa.Column(name, sa.SmallInteger(), nullable=True) for name in _RATINGS),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column(
            "estimated",
            postgresql.ARRAY(sa.Text()),
            nullable=False,
            server_default="{}",
        ),
    )
    op.create_foreign_key(
        "reflections_entry",
        "reflections",
        "entries",
        ["id", "user_id", "local_date"],
        ["id", "user_id", "local_date"],
        ondelete="CASCADE",
        onupdate="CASCADE",
    )
    for name in _RATINGS:
        op.create_check_constraint(
            f"reflections_{name}", "reflections", f"{name} BETWEEN 1 AND 5"
        )
    op.create_check_constraint(
        "reflections_estimated", "reflections", f"estimated <@ {_array(_RATINGS)}"
    )
    op.execute("REVOKE UPDATE, DELETE, TRUNCATE ON reflections FROM koach_app")
    op.execute(
        f"GRANT UPDATE ({', '.join(_RATINGS)}, note, estimated, deleted_at)"
        " ON reflections TO koach_app"
    )

    for table, estimable in (
        ("meals", _NUTRIENTS),
        ("portions", ("amount", *_NUTRIENTS)),
        ("usual_meal_portions", ("amount", *_NUTRIENTS)),
    ):
        for name in _NEW_NUTRIENTS:
            op.add_column(table, sa.Column(name, sa.Numeric(), nullable=True))
            op.create_check_constraint(f"{table}_{name}", table, f"{name} >= 0")
        op.drop_constraint(f"{table}_estimated", table, type_="check")
        op.create_check_constraint(
            f"{table}_estimated", table, f"estimated <@ {_array(estimable)}"
        )
        op.execute(
            f"GRANT UPDATE ({', '.join(_NEW_NUTRIENTS)}) ON {table} TO koach_app"
        )

    op.drop_constraint("habits_nutrient", "habits", type_="check")
    op.create_check_constraint(
        "habits_nutrient",
        "habits",
        f"nutrient IN ({', '.join(f"'{name}'" for name in _NUTRIENTS)})",
    )


def downgrade() -> None:
    """Migrations are forward-only (constitution 6.5)."""
    raise NotImplementedError("Koach migrations are forward-only")
