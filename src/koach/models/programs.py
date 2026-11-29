"""Programs, their slots and their runs (T48, TDD R2 5.5, D29, PROP-1).

A program is a sequence of workout templates by week and weekday, and may run
in a system (SEA-2a). Its slot list is replaced whole, as a template's
exercise list is (D3): live positions are unique per week and weekday, so of
two overlapping saves the later conflicts. Slot IDs are derived from the
program and how many slot rows it has had, so the same save in an offer's dry
run and at Apply makes the same IDs, and any edit between them makes new ones.

Starting a program makes a run, so the same program can start again; each
planned workout a run makes names it (`planned_workouts.program_run_id`). Editing or
removing a program never touches planned workouts already made (constitution
1.7, Q17 default, awaiting Matt).
"""

from datetime import date, datetime
from uuid import UUID

from sqlalchemy import Date, DateTime, ForeignKeyConstraint, Integer, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from koach.db import Base
from koach.models.base import UserOwned


class Program(UserOwned, Base):
    __tablename__ = "programs"
    __table_args__ = (
        ForeignKeyConstraint(
            ["system_id", "user_id"], ["systems.id", "systems.user_id"]
        ),
    )

    name: Mapped[str] = mapped_column(Text)
    system_id: Mapped[UUID | None] = mapped_column()
    weeks: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class ProgramSlot(UserOwned, Base):
    """A template on a weekday of a week; `position` orders a day's slots."""

    __tablename__ = "program_slots"
    __table_args__ = (
        ForeignKeyConstraint(
            ["program_id", "user_id"],
            ["programs.id", "programs.user_id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["template_id", "user_id"],
            ["workout_templates.id", "workout_templates.user_id"],
        ),
    )

    program_id: Mapped[UUID] = mapped_column()
    week: Mapped[int] = mapped_column(Integer)
    weekday: Mapped[int] = mapped_column(Integer)
    position: Mapped[int] = mapped_column(Integer)
    template_id: Mapped[UUID] = mapped_column()


class ProgramRun(UserOwned, Base):
    __tablename__ = "program_runs"
    __table_args__ = (
        ForeignKeyConstraint(
            ["program_id", "user_id"],
            ["programs.id", "programs.user_id"],
            ondelete="CASCADE",
        ),
    )

    program_id: Mapped[UUID] = mapped_column()
    starts_on: Mapped[date] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
