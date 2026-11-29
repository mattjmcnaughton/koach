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
    name.

    A connection (R3, ADR 0011) is a row here too, with its client's ID and
    host: its `key_hash` is the current access token's SHA-256, which lasts
    until `expires_at`, and refresh rotates it with the refresh token. Every
    connection column is null for a key.
    """

    __tablename__ = "api_keys"

    name: Mapped[str] = mapped_column(Text)
    key_hash: Mapped[str] = mapped_column(Text, unique=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # A connection's client ID (its metadata document's URL), and the host
    # that published it, shown in You.
    client_id: Mapped[str | None] = mapped_column(Text)
    client_host: Mapped[str | None] = mapped_column(Text)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    refresh_digest: Mapped[str | None] = mapped_column(Text, unique=True)
    # The refresh token the current one replaced: presenting it revokes.
    previous_refresh_digest: Mapped[str | None] = mapped_column(Text, unique=True)
    refresh_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
