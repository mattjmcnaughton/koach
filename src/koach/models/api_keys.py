"""API keys: how an external agent reaches Koach's MCP server (D15, TDD 8a)."""

from datetime import datetime

from sqlalchemy import DateTime, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from koach.db import Base
from koach.models.base import UserOwned


class ApiKey(UserOwned, Base):
    """One external agent's key: its name, and the SHA-256 of the key itself.

    The key is shown once, when it is created, and never stored: `key_hash` is
    all Koach keeps, so the audit log never holds a key either. Revoking stamps
    `revoked_at` and keeps the row, so what the agent recorded still shows its
    name. R3's OAuth connections are rows here too, with a client ID.
    """

    __tablename__ = "api_keys"

    name: Mapped[str] = mapped_column(Text)
    key_hash: Mapped[str] = mapped_column(Text, unique=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
