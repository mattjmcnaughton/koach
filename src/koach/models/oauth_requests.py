"""An OAuth authorize request, from the client's redirect to the code's redemption.

Sign-in state, like `SignInStart` (R3 TDD 5.1): not User data, no audit
trigger, pruned a day after it expires.
"""

from datetime import datetime
from typing import Literal
from uuid import UUID

from sqlalchemy import Boolean, DateTime, ForeignKey, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from koach.db import Base

RequestStatus = Literal["pending", "approved", "denied"]


class OAuthRequest(Base):
    """One client's request to connect, bound to the browser that started it.

    The browser holds the binding in the `koach_oauth` cookie; only its
    SHA-256 is stored, as is the code's. The person who answers it is
    `user_id`, and the connection its code created is `api_key_id`; both
    cascade, so Delete all my data removes the User's requests too.
    """

    __tablename__ = "oauth_requests"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    client_id: Mapped[str] = mapped_column(Text)
    client_name: Mapped[str] = mapped_column(Text)
    client_host: Mapped[str] = mapped_column(Text)
    redirect_uri: Mapped[str] = mapped_column(Text)
    # Every redirect URI the client lists is loopback: it runs on a computer.
    loopback: Mapped[bool] = mapped_column(Boolean)
    code_challenge: Mapped[str] = mapped_column(Text)
    state: Mapped[str | None] = mapped_column(Text)
    binding_digest: Mapped[str] = mapped_column(Text)
    user_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE")
    )
    status: Mapped[RequestStatus] = mapped_column(Text, server_default="pending")
    name: Mapped[str | None] = mapped_column(Text)
    answered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    code_digest: Mapped[str | None] = mapped_column(Text, unique=True)
    code_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    code_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    api_key_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("api_keys.id", ondelete="CASCADE")
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
