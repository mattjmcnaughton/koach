"""Persistence models for seasons, planned training, and actual training."""

from __future__ import annotations

import uuid  # noqa: TC003 - SQLAlchemy resolves annotations at runtime.
from datetime import date, datetime  # noqa: TC003 - resolved by SQLAlchemy.
from typing import Any, Literal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from koach.db import Base
from koach.models.base import UUIDAuditMixin

ACTIVITY_CHECK = "activity_type IN ('strength', 'run', 'ride', 'ruck', 'walk', 'other')"
WorkoutOutcome = Literal["completed", "partial", "skipped", "replaced"]
TRIM_CHARS = (
    r"U&' \0009\000A\000B\000C\000D\001C\001D\001E\001F\0085\00A0\1680"
    r"\2000\2001\2002\2003\2004\2005\2006\2007\2008\2009\200A"
    r"\2028\2029\202F\205F\3000'"
)


def nonblank(column: str) -> str:
    """Postgres check expression matching Python's Unicode-aware strip."""
    return f"btrim({column}, {TRIM_CHARS}) <> ''"


class Account(UUIDAuditMixin, Base):
    """Authenticated ownership boundary for all personal data."""

    __tablename__ = "account"
    __table_args__ = (
        UniqueConstraint(
            "auth_issuer", "auth_subject", name="uq_account_auth_identity"
        ),
        CheckConstraint(nonblank("auth_issuer"), name="ck_account_auth_issuer"),
        CheckConstraint(nonblank("auth_subject"), name="ck_account_auth_subject"),
        CheckConstraint(nonblank("time_zone"), name="ck_account_time_zone"),
    )

    auth_issuer: Mapped[str] = mapped_column(Text, nullable=False)
    auth_subject: Mapped[str] = mapped_column(Text, nullable=False)
    time_zone: Mapped[str] = mapped_column(String(255), nullable=False)


class HealthSeason(UUIDAuditMixin, Base):
    """An account's explicitly selected health chapter."""

    __tablename__ = "health_season"
    __table_args__ = (
        ForeignKeyConstraint(
            ["account_id"],
            ["account.id"],
            ondelete="RESTRICT",
            name="fk_season_account",
        ),
        UniqueConstraint("account_id", "id", name="uq_health_season_account_id_id"),
        CheckConstraint(nonblank("name"), name="ck_health_season_name"),
        CheckConstraint(
            "ends_on IS NULL OR ends_on >= starts_on",
            name="ck_health_season_date_range",
        ),
        Index(
            "uq_health_season_current_account",
            "account_id",
            unique=True,
            postgresql_where=text("is_current = true"),
        ),
    )

    account_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    starts_on: Mapped[date] = mapped_column(Date, nullable=False)
    ends_on: Mapped[date | None] = mapped_column(Date)
    is_current: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )


class Goal(UUIDAuditMixin, Base):
    """A desired change and optional strategy within one season."""

    __tablename__ = "goal"
    __table_args__ = (
        ForeignKeyConstraint(
            ["account_id"], ["account.id"], ondelete="RESTRICT", name="fk_goal_account"
        ),
        ForeignKeyConstraint(
            ["account_id", "season_id"],
            ["health_season.account_id", "health_season.id"],
            ondelete="RESTRICT",
            name="fk_goal_season_owner",
        ),
        UniqueConstraint("account_id", "id", name="uq_goal_account_id_id"),
        CheckConstraint(nonblank("description"), name="ck_goal_description"),
        CheckConstraint(
            f"strategy IS NULL OR {nonblank('strategy')}", name="ck_goal_strategy"
        ),
        Index("ix_goal_account_season", "account_id", "season_id"),
    )

    account_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    season_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    description: Mapped[str] = mapped_column(String(500), nullable=False)
    strategy: Mapped[str | None] = mapped_column(String(2000))


class WorkoutTemplate(UUIDAuditMixin, Base):
    """Mutable reusable workout definition."""

    __tablename__ = "workout_template"
    __table_args__ = (
        ForeignKeyConstraint(
            ["account_id"],
            ["account.id"],
            ondelete="RESTRICT",
            name="fk_workout_template_account",
        ),
        UniqueConstraint("account_id", "id", name="uq_workout_template_account_id_id"),
        CheckConstraint(nonblank("name"), name="ck_workout_template_name"),
        CheckConstraint(ACTIVITY_CHECK, name="ck_workout_template_activity_type"),
    )

    account_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    activity_type: Mapped[str] = mapped_column(String(20), nullable=False)
    prescription: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PlannedWorkout(UUIDAuditMixin, Base):
    """Immutable intended-work snapshot for a date."""

    __tablename__ = "planned_workout"
    __table_args__ = (
        ForeignKeyConstraint(
            ["account_id"],
            ["account.id"],
            ondelete="RESTRICT",
            name="fk_planned_workout_account",
        ),
        ForeignKeyConstraint(
            ["account_id", "season_id"],
            ["health_season.account_id", "health_season.id"],
            ondelete="RESTRICT",
            name="fk_planned_workout_season_owner",
        ),
        ForeignKeyConstraint(
            ["account_id", "template_id"],
            ["workout_template.account_id", "workout_template.id"],
            ondelete="RESTRICT",
            name="fk_planned_workout_template_owner",
        ),
        UniqueConstraint("account_id", "id", name="uq_planned_workout_account_id_id"),
        UniqueConstraint(
            "account_id",
            "season_id",
            "id",
            name="uq_planned_workout_account_season_id",
        ),
        CheckConstraint(nonblank("name"), name="ck_planned_workout_name"),
        CheckConstraint(ACTIVITY_CHECK, name="ck_planned_workout_activity_type"),
        CheckConstraint(
            "outcome IS NULL OR outcome IN "
            "('completed', 'partial', 'skipped', 'replaced')",
            name="ck_planned_workout_outcome",
        ),
        CheckConstraint(
            f"outcome_note IS NULL OR {nonblank('outcome_note')}",
            name="ck_planned_workout_outcome_note",
        ),
        Index("ix_planned_workout_account_date", "account_id", "planned_on"),
    )

    account_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    season_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    template_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    planned_on: Mapped[date] = mapped_column(Date, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    activity_type: Mapped[str] = mapped_column(String(20), nullable=False)
    prescription: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    outcome: Mapped[WorkoutOutcome | None] = mapped_column(String(20))
    outcome_note: Mapped[str | None] = mapped_column(String(2000))


class PlannedRestDay(UUIDAuditMixin, Base):
    """An explicit intention to leave one local date for recovery."""

    __tablename__ = "planned_rest_day"
    __table_args__ = (
        ForeignKeyConstraint(
            ["account_id"],
            ["account.id"],
            ondelete="RESTRICT",
            name="fk_planned_rest_day_account",
        ),
        ForeignKeyConstraint(
            ["account_id", "season_id"],
            ["health_season.account_id", "health_season.id"],
            ondelete="RESTRICT",
            name="fk_planned_rest_day_season_owner",
        ),
        UniqueConstraint("account_id", "id", name="uq_planned_rest_day_account_id_id"),
        UniqueConstraint(
            "account_id", "planned_on", name="uq_planned_rest_day_account_date"
        ),
        Index("ix_planned_rest_day_account_season", "account_id", "season_id"),
    )

    account_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    season_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    planned_on: Mapped[date] = mapped_column(Date, nullable=False)


class TrainingSession(UUIDAuditMixin, Base):
    """One occurrence of actual training, planned or unplanned."""

    __tablename__ = "training_session"
    __table_args__ = (
        ForeignKeyConstraint(
            ["account_id"],
            ["account.id"],
            ondelete="RESTRICT",
            name="fk_training_session_account",
        ),
        ForeignKeyConstraint(
            ["account_id", "season_id"],
            ["health_season.account_id", "health_season.id"],
            ondelete="RESTRICT",
            name="fk_training_session_season_owner",
        ),
        ForeignKeyConstraint(
            ["account_id", "season_id", "planned_workout_id"],
            [
                "planned_workout.account_id",
                "planned_workout.season_id",
                "planned_workout.id",
            ],
            ondelete="RESTRICT",
            name="fk_training_session_plan_owner_season",
        ),
        UniqueConstraint("account_id", "id", name="uq_training_session_account_id_id"),
        UniqueConstraint(
            "planned_workout_id", name="uq_training_session_planned_workout"
        ),
        CheckConstraint(nonblank("name"), name="ck_training_session_name"),
        CheckConstraint(ACTIVITY_CHECK, name="ck_training_session_activity_type"),
        CheckConstraint(
            f"note IS NULL OR {nonblank('note')}", name="ck_training_session_note"
        ),
        Index("ix_training_session_account_date", "account_id", "performed_on"),
        Index("ix_training_session_account_season", "account_id", "season_id"),
    )

    account_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    season_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False)
    planned_workout_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    performed_on: Mapped[date] = mapped_column(Date, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    activity_type: Mapped[str] = mapped_column(String(20), nullable=False)
    performance: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    note: Mapped[str | None] = mapped_column(String(2000))
