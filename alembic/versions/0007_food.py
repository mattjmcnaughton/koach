"""Food: meals, portions, drinks and usual meals (T12, ADR 0006, TDD 5.3, 5.4).

Revision ID: 0007
Revises: 0005
Create Date: 2026-11-29

The ticket's number is 0007, after the conversation ticket's 0006. Until that
lands this revision follows 0005, the head on main; the merge queue sets
`down_revision` to the head it lands on.

Additive only: the release still running between migrate and deploy reads and
writes none of these tables, and no existing table or function changes.
`entries_kind` already allows `meal` and `drink`.

- `meals` and `drinks` are children of `entries`, keyed by the entry's ID, with
  the composite foreign key `measurements` uses, so a child follows its entry's
  date and has the same owner.
- `portions` belong to a meal. A meal holds portions or totals, never both: its
  totals add up from its portions (FOOD-1, constitution 1.6), which the service
  enforces, because a `CHECK` cannot read another table.
- `usual_meals` hold `usual_meal_portions`, copied onto a meal when it is
  recorded from one, marks and all (D5, TDD 5.4). A meal keeps the ID of the
  usual meal it came from, and a usual meal the meal it was saved from, so
  repeating either create with another is a conflict.
- Every value is nullable (constitution 1.1), except a portion's food, which is
  what makes it a portion; amounts are 0 or more. Food labels
  are the five of FOOD-2. `estimated` names a row's estimated columns (D10),
  limited by a `CHECK` to that table's own.

All are User data, made with `create_user_table`, so Delete all my data's
cascade removes them.

Grants: rows are soft-deleted, never deleted or truncated, so `koach_app` loses
DELETE and TRUNCATE on every table, and may update only the values a person
or agent edits, their marks and `deleted_at`. A meal's or drink's date follows
its entry through the foreign key, whose cascade runs as the table owner.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op
from koach.migrations import create_user_table

revision: str = "0007"
down_revision: str | Sequence[str] | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_NUTRIENTS = ("calories", "protein", "carbs", "fat")
_LABELS = "ARRAY['vegetable', 'fruit', 'whole_grain', 'legume', 'ultra_processed']"


def _estimated() -> sa.Column:
    return sa.Column(
        "estimated", postgresql.ARRAY(sa.Text()), nullable=False, server_default="{}"
    )


def _nutrients() -> list[sa.Column]:
    return [sa.Column(name, sa.Numeric(), nullable=True) for name in _NUTRIENTS]


def _not_negative(table: str, *columns: str) -> None:
    for column in columns:
        op.create_check_constraint(f"{table}_{column}", table, f"{column} >= 0")


def _marks(table: str, *columns: str) -> None:
    names = ", ".join(f"'{column}'" for column in columns)
    op.create_check_constraint(
        f"{table}_estimated", table, f"estimated <@ ARRAY[{names}]::text[]"
    )


def _entry_child(table: str) -> None:
    op.create_foreign_key(
        f"{table}_entry",
        table,
        "entries",
        ["id", "user_id", "local_date"],
        ["id", "user_id", "local_date"],
        ondelete="CASCADE",
        onupdate="CASCADE",
    )


def _portion_columns(parent: str) -> list[sa.Column]:
    return [
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(parent, sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("food", sa.Text(), nullable=False),
        sa.Column("amount", sa.Text(), nullable=True),
        *_nutrients(),
        sa.Column(
            "labels", postgresql.ARRAY(sa.Text()), nullable=False, server_default="{}"
        ),
        _estimated(),
    ]


def _portion_rules(table: str, parent: str, parent_table: str) -> None:
    op.create_foreign_key(
        f"{table}_{parent_table}",
        table,
        parent_table,
        [parent, "user_id"],
        ["id", "user_id"],
        ondelete="CASCADE",
    )
    op.create_index(f"ix_{table}_{parent}", table, [parent])
    op.create_check_constraint(f"{table}_food", table, "btrim(food) <> ''")
    _not_negative(table, *_NUTRIENTS)
    op.create_check_constraint(f"{table}_labels", table, f"labels <@ {_LABELS}")
    _marks(table, "amount", *_NUTRIENTS)


_PORTION_UPDATES = "position, food, amount, calories, protein, carbs, fat, labels"


def upgrade() -> None:
    """Create the food tables, with koach_app's grants."""
    create_user_table(
        "usual_meals",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column(
            "words", postgresql.ARRAY(sa.Text()), nullable=False, server_default="{}"
        ),
        sa.Column("from_meal_id", sa.Uuid(), nullable=True),
    )
    op.create_unique_constraint(
        "uq_usual_meals_id_user_id", "usual_meals", ["id", "user_id"]
    )
    op.create_check_constraint("usual_meals_name", "usual_meals", "btrim(name) <> ''")
    # One live usual meal per name, so the agent recognizes one (AGT-7).
    op.create_index(
        "uq_usual_meals_name",
        "usual_meals",
        ["user_id", sa.text("lower(name)")],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    create_user_table(
        "meals",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("local_date", sa.Date(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        *_nutrients(),
        sa.Column("usual_meal_id", sa.Uuid(), nullable=True),
        _estimated(),
    )
    _entry_child("meals")
    # The target of each portion's (meal_id, user_id) foreign key.
    op.create_unique_constraint("uq_meals_id_user_id", "meals", ["id", "user_id"])
    op.create_foreign_key(
        "meals_usual_meal",
        "meals",
        "usual_meals",
        ["usual_meal_id", "user_id"],
        ["id", "user_id"],
    )
    op.create_foreign_key(
        "usual_meals_from_meal",
        "usual_meals",
        "meals",
        ["from_meal_id", "user_id"],
        ["id", "user_id"],
    )
    _not_negative("meals", *_NUTRIENTS)
    _marks("meals", *_NUTRIENTS)

    create_user_table("portions", *_portion_columns("meal_id"))
    _portion_rules("portions", "meal_id", "meals")

    create_user_table("usual_meal_portions", *_portion_columns("usual_meal_id"))
    _portion_rules("usual_meal_portions", "usual_meal_id", "usual_meals")

    create_user_table(
        "drinks",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("local_date", sa.Date(), nullable=False),
        sa.Column("what", sa.Text(), nullable=True),
        sa.Column("volume_ml", sa.Numeric(), nullable=True),
        sa.Column("calories", sa.Numeric(), nullable=True),
        _estimated(),
    )
    _entry_child("drinks")
    _not_negative("drinks", "volume_ml", "calories")
    _marks("drinks", "volume_ml", "calories")

    updatable = {
        "usual_meals": "name, words",
        "meals": "description, calories, protein, carbs, fat, estimated",
        "portions": f"{_PORTION_UPDATES}, estimated",
        "usual_meal_portions": f"{_PORTION_UPDATES}, estimated",
        "drinks": "what, volume_ml, calories, estimated",
    }
    for table, columns in updatable.items():
        op.execute(f"REVOKE UPDATE, DELETE, TRUNCATE ON {table} FROM koach_app")
        op.execute(f"GRANT UPDATE ({columns}, deleted_at) ON {table} TO koach_app")


def downgrade() -> None:
    """Migrations are forward-only (constitution 6.5)."""
    raise NotImplementedError("Koach migrations are forward-only")
