"""Push devices and reminder sends (T79, plan 1.7, as Aleph's `devices`).

Neither is User data in the audit log's sense (`tests/unit/test_user_tables.py`
lists them), and both cascade with the User:

- `push_devices`: one row per Web Push subscription a browser gave Koach. The
  endpoint and keys are capabilities, like a Sign-in's token, so they are
  never copied into `audit_log`, logs or spans (constitution 5.4, 8.2). An
  endpoint registered again by another User moves to them, as the browser has
  changed hands. Unregistering or a push service's 404 or 410 deletes the row.
- `reminder_sends`: one row per User, kind and local date, inserted before a
  reminder is worked out and sent, so it goes at most once a day across ticks
  and machines (Aleph's `reminder_sends`).
"""

from datetime import date, datetime
from uuid import UUID

from sqlalchemy import Date, DateTime, ForeignKey, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from koach.db import Base
from koach.domain.reminders import ReminderKind, SendOutcome


class PushDevice(Base):
    __tablename__ = "push_devices"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    endpoint: Mapped[str] = mapped_column(Text, unique=True)
    p256dh: Mapped[str] = mapped_column(Text)
    auth: Mapped[str] = mapped_column(Text)
    user_agent: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class ReminderSend(Base):
    __tablename__ = "reminder_sends"

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    kind: Mapped[ReminderKind] = mapped_column(Text, primary_key=True)
    local_date: Mapped[date] = mapped_column(Date, primary_key=True)
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # Null while it is being worked out and sent.
    outcome: Mapped[SendOutcome | None] = mapped_column(Text)
