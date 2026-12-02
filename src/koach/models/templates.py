"""Workout templates and their set targets (T14, D3, TRN-3, TRN-4, TDD 5.6).

A template names an activity type and, for strength work, lists exercises in
order, each with its set targets in order. `workout_exercises` and
`set_targets` are one shape for templates and, from T15, planned workouts:
each workout exercise belongs to exactly one of the two. Planning copies a
template's rows into new rows of the planned workout, so a later template edit
never changes a plan (constitution 1.7).

A save sends the whole exercise and set list and replaces the old rows. Live
positions are unique, so of two overlapping saves the later gets a conflict,
and its retry replaces the list again (D3).

Targets are intentions, not measurements: they carry no estimate marks. Loads
are in kg and distances in metres (6.2).
"""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKeyConstraint,
    Integer,
    Numeric,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from koach.db import Base
from koach.domain.set_targets import LoadKind, SegmentLabel
from koach.domain.training import ActivityType, SetType
from koach.models.base import UserOwned


class WorkoutTemplate(UserOwned, Base):
    __tablename__ = "workout_templates"

    name: Mapped[str] = mapped_column(Text)
    activity_type: Mapped[ActivityType] = mapped_column(Text)
    # The goal it is mainly for, one of `template_goals` (T72).
    focus_goal_id: Mapped[UUID | None] = mapped_column()
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class TemplateGoal(UserOwned, Base):
    """A goal a template's workouts count toward by default (T72)."""

    __tablename__ = "template_goals"

    template_id: Mapped[UUID] = mapped_column()
    goal_id: Mapped[UUID] = mapped_column()
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class WorkoutExercise(UserOwned, Base):
    """An exercise at a position in a template or a planned workout."""

    __tablename__ = "workout_exercises"
    __table_args__ = (
        ForeignKeyConstraint(
            ["template_id", "user_id"],
            ["workout_templates.id", "workout_templates.user_id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["exercise_id", "user_id"],
            ["exercises.id", "exercises.user_id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["planned_workout_id", "user_id"],
            ["planned_workouts.id", "planned_workouts.user_id"],
            ondelete="CASCADE",
        ),
    )

    template_id: Mapped[UUID | None] = mapped_column()
    planned_workout_id: Mapped[UUID | None] = mapped_column()
    position: Mapped[int] = mapped_column(Integer)
    exercise_id: Mapped[UUID] = mapped_column()


class SetTargetRow(UserOwned, Base):
    """One intended set of a workout exercise; `position` orders them."""

    __tablename__ = "set_targets"
    __table_args__ = (
        ForeignKeyConstraint(
            ["workout_exercise_id", "user_id"],
            ["workout_exercises.id", "workout_exercises.user_id"],
            ondelete="CASCADE",
        ),
    )

    workout_exercise_id: Mapped[UUID] = mapped_column()
    position: Mapped[int] = mapped_column(Integer)
    set_type: Mapped[SetType] = mapped_column(Text)
    reps_min: Mapped[int | None] = mapped_column(Integer)
    reps_max: Mapped[int | None] = mapped_column(Integer)
    amrap: Mapped[bool] = mapped_column(Boolean, server_default="false")
    duration_seconds: Mapped[int | None] = mapped_column(Integer)
    distance_m: Mapped[Decimal | None] = mapped_column(Numeric)
    load_kind: Mapped[LoadKind | None] = mapped_column(Text)
    load_kg: Mapped[Decimal | None] = mapped_column(Numeric)
    load_percent: Mapped[Decimal | None] = mapped_column(Numeric)
    rest_seconds: Mapped[int | None] = mapped_column(Integer)
    # A run segment's target pace, seconds per km, and what the segment is
    # (warm-up, rep, jog, cool-down) (T73).
    pace_min_s_per_km: Mapped[Decimal | None] = mapped_column(Numeric)
    pace_max_s_per_km: Mapped[Decimal | None] = mapped_column(Numeric)
    label: Mapped[SegmentLabel | None] = mapped_column(Text)
