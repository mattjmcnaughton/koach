"""Model keys: the OpenRouter key each User's model calls are billed to (ADR 0007)."""

from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, Numeric, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from koach.db import Base
from koach.models.base import UserOwned

KeySource = Literal["own", "provisioned"]


class ModelKey(UserOwned, Base):
    """One live key per User: pasted by them (`own`) or provisioned for them.

    Audited User data that never holds the key: only its last four characters,
    as `hint`, and for a provisioned key OpenRouter's hash, which deletes it
    there, and its spend limit. Removing a key soft-deletes this row, so it
    still records that the User had one, and deletes its secret.
    """

    __tablename__ = "model_keys"

    source: Mapped[KeySource] = mapped_column(Text)
    hint: Mapped[str] = mapped_column(Text)
    openrouter_hash: Mapped[str | None] = mapped_column(Text)
    limit_usd: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    limit_reset: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class ModelKeySecret(Base):
    """A live key's Fernet ciphertext under MODEL_KEY_ENCRYPTION_KEY.

    Kept apart from `model_keys` so the key never reaches the audit log, and
    deleted, not soft-deleted, when the key is removed.
    """

    __tablename__ = "model_key_secrets"

    model_key_id: Mapped[UUID] = mapped_column(
        ForeignKey("model_keys.id", ondelete="CASCADE"), primary_key=True
    )
    ciphertext: Mapped[str] = mapped_column(Text)
