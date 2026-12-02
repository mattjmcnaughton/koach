"""Seasons, goals, systems, habits, habit targets and check-ins (T16, TDD 5.2).

A season holds goals and systems as peers; a system serves one or more goals
through `system_goals`, every goal has at least one, and a system holds zero or
more habits, each in one home system (D17, T71). Goals, systems and habits are never
hard-deleted: removing one sets `ended_on` (D2). Each child repeats its User
through a composite foreign key to its parent, so a tree has one owner.

Migration 0009 creates the tables and the `CHECK` constraints that keep a
goal's reading (D18) and a habit's measure and matcher (D1) to the allowed
combinations.
"""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from sqlalchemy import Boolean, Date, DateTime, Integer, Numeric, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from koach.db import Base
from koach.domain.seasons import (
    ActivityType,
    FoodLabel,
    GoalDirection,
    GoalKind,
    GoalReads,
    HabitMeasurementKind,
    Matcher,
    Measure,
    Nutrient,
    Period,
    TargetDirection,
)
from koach.models.base import UserOwned

Source = Literal["person", "agent", "device"]


def _created_at() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now())


class Season(UserOwned, Base):
    __tablename__ = "seasons"

    name: Mapped[str] = mapped_column(Text)
    starts_on: Mapped[date] = mapped_column(Date)
    ends_on: Mapped[date | None] = mapped_column(Date)
    is_current: Mapped[bool] = mapped_column(Boolean, server_default="false")
    created_at: Mapped[datetime] = _created_at()


class Goal(UserOwned, Base):
    """A quantifiable result (D18); kind, end date and reading are fixed (SEA-2f)."""

    __tablename__ = "goals"

    season_id: Mapped[UUID]
    title: Mapped[str] = mapped_column(Text)
    identity: Mapped[str | None] = mapped_column(Text)
    position: Mapped[int] = mapped_column(Integer)
    started_on: Mapped[date] = mapped_column(Date)
    ended_on: Mapped[date | None] = mapped_column(Date)
    kind: Mapped[GoalKind] = mapped_column(Text)
    end_date: Mapped[date | None] = mapped_column(Date)
    reads: Mapped[GoalReads] = mapped_column(Text)
    exercise_id: Mapped[UUID | None]
    reps: Mapped[int | None] = mapped_column(Integer)
    # best_time: the distance it times, metres (T71).
    distance_m: Mapped[Decimal | None] = mapped_column(Numeric)
    unit: Mapped[str | None] = mapped_column(Text)
    direction: Mapped[GoalDirection] = mapped_column(Text)
    threshold: Mapped[Decimal] = mapped_column(Numeric)
    threshold_high: Mapped[Decimal | None] = mapped_column(Numeric)
    created_at: Mapped[datetime] = _created_at()


class System(UserOwned, Base):
    """A system of a season, serving one or more goals through `system_goals`.

    `goal_id` is the first goal it serves, kept written so a rollback to the
    release before T71 still reads every system; T84 drops it. A system
    written by that release has no `season_id` until T84's backfill.
    """

    __tablename__ = "systems"

    season_id: Mapped[UUID | None]
    goal_id: Mapped[UUID | None]
    title: Mapped[str] = mapped_column(Text)
    when_where: Mapped[str | None] = mapped_column(Text)
    position: Mapped[int] = mapped_column(Integer)
    started_on: Mapped[date] = mapped_column(Date)
    ended_on: Mapped[date | None] = mapped_column(Date)
    created_at: Mapped[datetime] = _created_at()


class SystemGoal(UserOwned, Base):
    """A system serves a goal (T71). Unlinking soft-deletes the row."""

    __tablename__ = "system_goals"

    system_id: Mapped[UUID]
    goal_id: Mapped[UUID]
    created_at: Mapped[datetime] = _created_at()


class Habit(UserOwned, Base):
    __tablename__ = "habits"

    system_id: Mapped[UUID]
    title: Mapped[str] = mapped_column(Text)
    cue: Mapped[str | None] = mapped_column(Text)
    position: Mapped[int] = mapped_column(Integer)
    started_on: Mapped[date] = mapped_column(Date)
    ended_on: Mapped[date | None] = mapped_column(Date)
    period: Mapped[Period] = mapped_column(Text)
    measure: Mapped[Measure] = mapped_column(Text)
    matcher: Mapped[Matcher | None] = mapped_column(Text)
    activity_type: Mapped[ActivityType | None] = mapped_column(Text)
    nutrient: Mapped[Nutrient | None] = mapped_column(Text)
    food_label: Mapped[FoodLabel | None] = mapped_column(Text)
    measurement_kind: Mapped[HabitMeasurementKind | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _created_at()


class HabitTarget(UserOwned, Base):
    """The target from `effective_from` on; a null value means none (SEA-4)."""

    __tablename__ = "habit_targets"

    habit_id: Mapped[UUID]
    effective_from: Mapped[date] = mapped_column(Date)
    value: Mapped[Decimal | None] = mapped_column(Numeric)
    direction: Mapped[TargetDirection | None] = mapped_column(Text)
    tolerance: Mapped[Decimal | None] = mapped_column(Numeric)
    created_at: Mapped[datetime] = _created_at()


class CheckIn(UserOwned, Base):
    """The answer for a habit's period, keyed by the period's first day (SEA-5)."""

    __tablename__ = "check_ins"

    habit_id: Mapped[UUID]
    period_start: Mapped[date] = mapped_column(Date)
    answer: Mapped[bool] = mapped_column(Boolean)
    source: Mapped[Source] = mapped_column(Text)
    agent_id: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _created_at()
