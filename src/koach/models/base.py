"""Declarative base and the columns every User-data table carries (ADR 0005)."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column


class UserOwned:
    """Mixin for User-data tables: a client-chosen ID, the owning User, soft delete.

    The table's migration must create it with `koach.migrations.create_user_table`,
    which adds the same columns and the audit trigger. A child table keyed by its
    parent's ID (ADR 0006) redeclares `id` with the foreign key.
    """

    id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
