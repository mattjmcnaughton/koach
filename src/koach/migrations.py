"""Migration helper for User-data tables (ADR 0005).

Use it from an Alembic migration for every table that holds a User's data, so
the table has its User foreign key, `deleted_at` and audit trigger. Pair the
model with `koach.models.base.UserOwned`; `tests/unit/test_user_tables.py`
fails the build when a model's table misses any of them.
"""

import sqlalchemy as sa

from alembic import op


def create_user_table(name: str, *columns: sa.Column) -> None:
    """Create a User-data table with `user_id`, `deleted_at` and its audit trigger.

    Unique indexes on the table must be partial (`WHERE deleted_at IS NULL`), so a
    deleted row never blocks a new one (U7).
    """
    op.create_table(
        name,
        *columns,
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(f"ix_{name}_user_id", name, ["user_id"])
    op.execute(
        f"CREATE TRIGGER {name}_audit AFTER INSERT OR UPDATE OR DELETE ON {name} "
        "FOR EACH ROW EXECUTE FUNCTION koach_audit()"
    )
