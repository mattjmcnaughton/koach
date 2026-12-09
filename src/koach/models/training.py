"""Exercises, training sessions and recorded sets (T13, D4, ADR 0006, TDD 5.6).

`exercises` is each User's own library, seeded at User creation. Recorded sets
refer to an exercise by ID, so renaming keeps history. Exercises are never
removed in R1.

A training session is an entry kind: `training_sessions` is the child of
`entries`, keyed by the entry's ID and repeating its User and date through a
foreign key that follows the entry, as `measurements` does. Its recorded sets
hang off it in `recorded_sets`, in order. Every value is nullable: unknown is
absent, never zero (constitution 1.1). Loads are in kg and distances in metres
(6.2).
"""

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    ARRAY,
    Date,
    DateTime,
    ForeignKeyConstraint,
    Integer,
    Numeric,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from koach.db import Base
from koach.domain.training import (
    ActivityType,
    LoadConvention,
    LoadUnit,
    MeasuredBy,
    SetType,
)
from koach.models.base import UserOwned

# The columns of `training_sessions` that can be estimates (D10).
SESSION_ESTIMABLE: tuple[str, ...] = ("duration_seconds", "distance_m")


class Exercise(UserOwned, Base):
    __tablename__ = "exercises"

    name: Mapped[str] = mapped_column(Text)
    load_convention: Mapped[LoadConvention] = mapped_column(Text)
    # How loads are entered and shown; they are stored in kg.
    unit: Mapped[LoadUnit] = mapped_column(Text)
    measured_by: Mapped[MeasuredBy] = mapped_column(Text)
    seed_key: Mapped[str | None] = mapped_column(Text)
    # The person's own form cues, which replace Koach's for this exercise
    # whole (`seeds.form_cues`); None shows Koach's, [] hides them all.
    form_cues: Mapped[list[str] | None] = mapped_column(ARRAY(Text))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class TrainingSession(UserOwned, Base):
    """The values of a training session entry (TRN-5)."""

    __tablename__ = "training_sessions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["id", "user_id", "local_date"],
            ["entries.id", "entries.user_id", "entries.local_date"],
            ondelete="CASCADE",
            onupdate="CASCADE",
        ),
        ForeignKeyConstraint(
            ["started_from_plan_item_id", "user_id"],
            ["plan_items.id", "plan_items.user_id"],
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    local_date: Mapped[date] = mapped_column(Date)
    activity_type: Mapped[ActivityType] = mapped_column(Text)
    duration_seconds: Mapped[int | None] = mapped_column(Integer)
    distance_m: Mapped[Decimal | None] = mapped_column(Numeric)
    effort: Mapped[int | None] = mapped_column(Integer)
    note: Mapped[str | None] = mapped_column(Text)
    estimated: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default="{}")
    # A live workout (T74): started then, and in progress until `finished_at`
    # is set. A session recorded after the fact has no start and is finished
    # when recorded. At most one per User is in progress (migration 0034).
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    # The plan item a live workout started from, so Finish writes its outcome.
    # ON DELETE SET NULL (started_from_plan_item_id) is in migration 0034.
    started_from_plan_item_id: Mapped[UUID | None] = mapped_column()


class RecordedSet(UserOwned, Base):
    """One set performed in a session; `position` orders them (TRN-5, TRN-5a).

    Reps stand alone; seconds and metres by how the exercise is measured, and
    a distance exercise's set may give its time too, so a run segment has a
    pace (T73). A
    bodyweight-plus-added set at bodyweight alone has `load_kg` 0; an unknown
    load is absent.
    """

    __tablename__ = "recorded_sets"
    __table_args__ = (
        ForeignKeyConstraint(
            ["session_id", "user_id"],
            ["training_sessions.id", "training_sessions.user_id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["exercise_id", "user_id"],
            ["exercises.id", "exercises.user_id"],
            ondelete="CASCADE",
        ),
        # ON DELETE SET NULL (set_target_id), which SQLAlchemy can't spell, is
        # in migration 0033; the schema always comes from the migrations.
        ForeignKeyConstraint(
            ["set_target_id", "user_id"],
            ["set_targets.id", "set_targets.user_id"],
        ),
    )

    session_id: Mapped[UUID] = mapped_column()
    position: Mapped[int] = mapped_column(Integer)
    exercise_id: Mapped[UUID] = mapped_column()
    set_type: Mapped[SetType] = mapped_column(Text)
    reps: Mapped[int | None] = mapped_column(Integer)
    duration_seconds: Mapped[int | None] = mapped_column(Integer)
    distance_m: Mapped[Decimal | None] = mapped_column(Numeric)
    load_kg: Mapped[Decimal | None] = mapped_column(Numeric)
    effort: Mapped[int | None] = mapped_column(Integer)
    # The planned set it answers (T73), so plan and actual compare per set.
    set_target_id: Mapped[UUID | None] = mapped_column()


class RunSplit(UserOwned, Base):
    """One split of a session, in `position` order: its time over its distance.

    Mile splits are 1609.344 m each, with the last often shorter; each split
    keeps its own distance, so another length needs no change. Splits are not
    recorded sets: records, best times and the plan's comparison never read
    them. Replaced whole, never edited in place (migration 0038).
    """

    __tablename__ = "run_splits"
    __table_args__ = (
        ForeignKeyConstraint(
            ["session_id", "user_id"],
            ["training_sessions.id", "training_sessions.user_id"],
            ondelete="CASCADE",
        ),
    )

    session_id: Mapped[UUID] = mapped_column()
    position: Mapped[int] = mapped_column(Integer)
    duration_seconds: Mapped[int] = mapped_column(Integer)
    distance_m: Mapped[Decimal] = mapped_column(Numeric)


class ExerciseNote(UserOwned, Base):
    """The person's note on one exercise in one session, at most one live
    (migration 0045). The session's own note is `TrainingSession.note`."""

    __tablename__ = "exercise_notes"
    __table_args__ = (
        ForeignKeyConstraint(
            ["session_id", "user_id"],
            ["training_sessions.id", "training_sessions.user_id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["exercise_id", "user_id"],
            ["exercises.id", "exercises.user_id"],
            ondelete="CASCADE",
        ),
    )

    session_id: Mapped[UUID] = mapped_column()
    exercise_id: Mapped[UUID] = mapped_column()
    note: Mapped[str] = mapped_column(Text)
