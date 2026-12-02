"""Data access for User-data tables: scoped to one User, soft delete by default.

Repositories never commit (U3); run them inside `services.unit_of_work`.
"""

from collections.abc import Sequence
from typing import Any
from uuid import UUID

from sqlalchemy import ColumnElement, Select, SQLColumnExpression, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from koach.models.base import UserOwned


def contains(
    column: SQLColumnExpression[str | None], words: str
) -> ColumnElement[bool]:
    """Whether `column` contains `words` as given, ignoring case: `%` and `_`
    are literal characters, not wildcards."""
    escaped = words.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return column.ilike(f"%{escaped}%", escape="\\")


class ConflictError(Exception):
    """A reused client ID with different input, or a unique-index violation.

    The API's error handler answers it with 409 and error code `conflict`.
    """


class UserRepository[M: UserOwned]:
    """Reads and repeat-safe writes of one User's rows of `model` (ADR 0005)."""

    model: type[M]

    def __init__(self, session: AsyncSession, user_id: UUID) -> None:
        self.session = session
        self.user_id = user_id

    def select(self) -> Select[tuple[M]]:
        """The User's rows that are not deleted (U7)."""
        return select(self.model).where(
            self.model.user_id == self.user_id, self.model.deleted_at.is_(None)
        )

    async def get(self, row_id: UUID) -> M | None:
        return await self.session.scalar(self.select().where(self.model.id == row_id))

    async def list(self) -> Sequence[M]:
        return (await self.session.scalars(self.select())).all()

    async def create(self, row_id: UUID, **values: Any) -> M:
        """Create with a client-chosen ID; repeating it returns the original row.

        Different input is `ConflictError`: another value for a field, a field
        the original set and the repeat leaves out, or an ID that is another
        User's or already deleted. A repeat writes nothing, so it adds no audit
        row.
        """
        created = await self.session.scalar(
            insert(self.model)
            .values(id=row_id, user_id=self.user_id, **values)
            .on_conflict_do_nothing(index_elements=["id"])
            .returning(self.model)
        )
        if created is not None:
            return created
        existing = await self.session.scalar(
            select(self.model)
            .where(self.model.id == row_id, self.model.user_id == self.user_id)
            .execution_options(populate_existing=True)
        )
        if (
            existing is None
            or existing.deleted_at is not None
            or any(
                getattr(existing, name) != values.get(name)
                for name in self._input_columns()
            )
        ):
            raise ConflictError(f"{row_id} already exists with different input")
        return existing

    def _input_columns(self) -> tuple[str, ...]:
        """Columns a create sets from its input; the rest are set by the server."""
        return tuple(
            column.key
            for column in self.model.__table__.columns  # ty: ignore[unresolved-attribute]
            if column.key not in ("id", "user_id", "deleted_at")
            and column.default is None
            and column.server_default is None
        )

    async def update(self, row_id: UUID, **values: Any) -> M | None:
        """Set fields on a live row; setting them again sets the same values."""
        row = await self.get(row_id)
        if row is None:
            return None
        for name, value in values.items():
            setattr(row, name, value)
        await self.session.flush()
        return row

    async def soft_delete(self, row_id: UUID) -> None:
        """Mark a row deleted; deleting again changes nothing (constitution 6.3)."""
        await self.session.execute(
            update(self.model)
            .where(
                self.model.id == row_id,
                self.model.user_id == self.user_id,
                self.model.deleted_at.is_(None),
            )
            .values(deleted_at=func.now())
        )
