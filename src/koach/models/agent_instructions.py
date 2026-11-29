"""Instructions and skills: what the person writes for agents (TDD 8b, AGT-23, AGT-24).

Only the person writes either, in the browser (`PERSON_ONLY`); every agent
reads them. Each row's `revision` rises with every change, so an edit from an
older revision is refused rather than overwriting a newer one.
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from koach.db import Base
from koach.models.base import UserOwned

INSTRUCTIONS_MAX = 20_000
SKILL_NAME_MAX = 60
SKILL_WHEN_TO_USE_MAX = 300
SKILL_INSTRUCTIONS_MAX = 20_000


class AgentInstructions(Base):
    """The User's Instructions, one row from their first save.

    A User without a row has empty Instructions at revision 0.
    """

    __tablename__ = "agent_instructions"

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    text: Mapped[str] = mapped_column(Text, server_default="")
    revision: Mapped[int] = mapped_column(server_default="0")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    # Never set: User data carries it (ADR 0005); emptying the text clears it.
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AgentSkill(UserOwned, Base):
    """A named skill; its live name is unique per User, ignoring case."""

    __tablename__ = "agent_skills"

    name: Mapped[str] = mapped_column(Text)
    when_to_use: Mapped[str] = mapped_column(Text)
    instructions: Mapped[str] = mapped_column(Text)
    enabled: Mapped[bool] = mapped_column(server_default="true")
    revision: Mapped[int] = mapped_column(server_default="0")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
