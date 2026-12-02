"""Plan items, planned workouts, planned rest and outcomes (T15, TDD 5.5).

Class tables, as entries are (ADR 0006). `plan_items` holds what every plan
item has: its kind and local date (constitution 6.1). A planned workout's own
values live in `planned_workouts`, keyed by the plan item's ID, and its
exercises and set targets are `workout_exercises` and `set_targets` rows it
owns (models/templates.py). Planned rest is the plan item alone (1.3).

`outcomes` is the person's account of what became of a plan item (PLAN-2). A
plan item has at most one live outcome (U14); none means unrecorded, never
skipped. Recording one writes only here, so a plan item's intended columns
never change when it is recorded (constitution 1.2).
"""

from datetime import date, datetime, time
from uuid import UUID

from sqlalchemy import Date, DateTime, ForeignKeyConstraint, Integer, Text, Time, func
from sqlalchemy.orm import Mapped, mapped_column

from koach.db import Base
from koach.domain.plans import OutcomeKind, PlanKind
from koach.domain.training import ActivityType
from koach.models.base import UserOwned
from koach.models.entries import Source


class PlanItem(UserOwned, Base):
    __tablename__ = "plan_items"

    kind: Mapped[PlanKind] = mapped_column(Text)
    local_date: Mapped[date] = mapped_column(Date)
    local_time: Mapped[time | None] = mapped_column(Time)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class PlannedWorkout(UserOwned, Base):
    """A workout's values; `template_id` names the template it came from.

    A program run's workouts also name the run and the program's week (T48),
    which "this and later weeks" reads; they keep both when removed (R5).
    """

    __tablename__ = "planned_workouts"
    __table_args__ = (
        ForeignKeyConstraint(
            ["id", "user_id"],
            ["plan_items.id", "plan_items.user_id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["template_id", "user_id"],
            ["workout_templates.id", "workout_templates.user_id"],
        ),
        ForeignKeyConstraint(
            ["program_run_id", "user_id"],
            ["program_runs.id", "program_runs.user_id"],
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    activity_type: Mapped[ActivityType] = mapped_column(Text)
    template_id: Mapped[UUID | None] = mapped_column()
    program_run_id: Mapped[UUID | None] = mapped_column()
    program_week: Mapped[int | None] = mapped_column(Integer)
    # The goal it is mainly for, one of `planned_workout_goals` (T72).
    focus_goal_id: Mapped[UUID | None] = mapped_column()


class PlannedWorkoutGoal(UserOwned, Base):
    """A goal a planned workout counts toward, copied from its template (T72)."""

    __tablename__ = "planned_workout_goals"

    planned_workout_id: Mapped[UUID] = mapped_column()
    goal_id: Mapped[UUID] = mapped_column()
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Outcome(UserOwned, Base):
    __tablename__ = "outcomes"
    __table_args__ = (
        ForeignKeyConstraint(
            ["plan_item_id", "user_id"],
            ["plan_items.id", "plan_items.user_id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["entry_id", "user_id"],
            ["entries.id", "entries.user_id"],
            ondelete="CASCADE",
        ),
    )

    plan_item_id: Mapped[UUID] = mapped_column()
    outcome: Mapped[OutcomeKind] = mapped_column(Text)
    reason: Mapped[str | None] = mapped_column(Text)
    entry_id: Mapped[UUID | None] = mapped_column()
    source: Mapped[Source] = mapped_column(Text)
    agent_id: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
