"""Sign-ins and the short-lived state of a sign-in in progress (ADR 0001)."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from koach.db import Base
from koach.models.base import UserOwned
from koach.models.profiles import Units


class SignIn(UserOwned, Base):
    """One browser or Home Screen app where the User is signed in.

    The cookie carries a random token; only its SHA-256 is stored. Signing out
    sets `deleted_at`, so the audit log keeps when each Sign-in ended.
    """

    __tablename__ = "sign_ins"

    token_hash: Mapped[str] = mapped_column(Text, unique=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    last_used_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    # The provider's ID token, sent back as `id_token_hint` when signing out so
    # the provider ends its own session without asking (RP-initiated logout).
    id_token: Mapped[str | None] = mapped_column(Text)


class SignInStart(Base):
    """A sign-in started but not finished: not User data, gone within 10 minutes.

    The browser holds `binding` in a cookie and the provider echoes `state`; both
    are stored hashed. The time zone and units come from the sign-in page and
    seed the profile (D8). `return_to` is where the callback lands instead of
    Today: only a consent page, `/connect/{uuid}` (R3 TDD 5.4).
    """

    __tablename__ = "sign_in_starts"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    state_hash: Mapped[str] = mapped_column(Text, unique=True)
    binding_hash: Mapped[str] = mapped_column(Text)
    nonce: Mapped[str] = mapped_column(Text)
    code_verifier: Mapped[str] = mapped_column(Text)
    time_zone: Mapped[str] = mapped_column(Text)
    units: Mapped[Units] = mapped_column(Text)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    return_to: Mapped[str | None] = mapped_column(Text)
