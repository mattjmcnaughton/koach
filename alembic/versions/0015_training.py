"""Exercises, training sessions and recorded sets (T13, D4, ADR 0006, TDD 5.6).

Revision ID: 0015
Revises: 0014
Create Date: 2026-11-29

Additive only: the release still running between migrate and deploy reads and
writes none of these tables. The one change it can see is `entries`' kind,
which already allows `training_session`; nothing else that exists changes.

`exercises` is each User's own library. A name is unique per User,
case-insensitive, among live rows, and `seed_key` is unique per User, so a
later seed adds none twice. Every existing User gets the seed list in their
units here, audited as their own write; new Users get it when they are
created (services/auth.py, `ensure_user`).

`training_sessions` is the child of `entries` for a training session, keyed by
the entry's ID and following its User and date, as `measurements` does.
`recorded_sets` hang off a session, in order, and name their exercise through
a foreign key that also carries the User, so a set can't refer to another
User's session or exercise. All three are made with `create_user_table`, so
Delete all my data's cascade removes them.

`goals.exercise_id` (T16) gets its foreign key to `exercises`, through the User
as well, so a personal-record goal names one of its own User's exercises. T16's
release refuses personal-record goals, so no row names one yet.

Grants: new tables get `koach_app`'s default SELECT, INSERT, UPDATE, DELETE.
None is ever hard-deleted, so `koach_app` loses DELETE and TRUNCATE on all
three, and UPDATE except on the columns a write may change: an exercise's
name, convention, unit and measured-by; a session's values, marks and
`deleted_at`; a set's values and `deleted_at`. A session's date follows its
entry through the foreign key, whose cascade runs as the table owner.
"""

from collections.abc import Sequence
from uuid import uuid4

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op
from koach.migrations import create_user_table
from koach.seeds.exercises import SEED_EXERCISES, seed_unit

revision: str = "0015"
down_revision: str | Sequence[str] | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create the three tables, grant koach_app, seed existing Users."""
    create_user_table(
        "exercises",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("load_convention", sa.Text(), nullable=False),
        sa.Column("unit", sa.Text(), nullable=False),
        sa.Column("measured_by", sa.Text(), nullable=False),
        sa.Column("seed_key", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_unique_constraint(
        "uq_exercises_id_user_id", "exercises", ["id", "user_id"]
    )
    op.create_check_constraint(
        "exercises_load_convention",
        "exercises",
        "load_convention IN ('total', 'per_hand', 'bodyweight_plus')",
    )
    op.create_check_constraint("exercises_unit", "exercises", "unit IN ('lb', 'kg')")
    op.create_check_constraint(
        "exercises_measured_by",
        "exercises",
        "measured_by IN ('reps', 'time', 'distance')",
    )
    op.create_check_constraint(
        "exercises_name", "exercises", "length(btrim(name)) BETWEEN 1 AND 80"
    )
    op.execute(
        "CREATE UNIQUE INDEX uq_exercises_name ON exercises (user_id, lower(name))"
        " WHERE deleted_at IS NULL"
    )
    op.create_index(
        "uq_exercises_seed_key",
        "exercises",
        ["user_id", "seed_key"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL AND seed_key IS NOT NULL"),
    )

    create_user_table(
        "training_sessions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("local_date", sa.Date(), nullable=False),
        sa.Column("activity_type", sa.Text(), nullable=False),
        sa.Column("duration_seconds", sa.Integer(), nullable=True),
        sa.Column("distance_m", sa.Numeric(), nullable=True),
        sa.Column("effort", sa.Integer(), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column(
            "estimated",
            postgresql.ARRAY(sa.Text()),
            nullable=False,
            server_default="{}",
        ),
    )
    op.create_foreign_key(
        "training_sessions_entry",
        "training_sessions",
        "entries",
        ["id", "user_id", "local_date"],
        ["id", "user_id", "local_date"],
        ondelete="CASCADE",
        onupdate="CASCADE",
    )
    op.create_unique_constraint(
        "uq_training_sessions_id_user_id", "training_sessions", ["id", "user_id"]
    )
    op.create_check_constraint(
        "training_sessions_activity_type",
        "training_sessions",
        "activity_type IN ('strength', 'ride', 'run', 'walk', 'ruck', 'other')",
    )
    op.create_check_constraint(
        "training_sessions_duration", "training_sessions", "duration_seconds >= 0"
    )
    op.create_check_constraint(
        "training_sessions_distance", "training_sessions", "distance_m >= 0"
    )
    op.create_check_constraint(
        "training_sessions_effort", "training_sessions", "effort BETWEEN 1 AND 10"
    )
    op.create_check_constraint(
        "training_sessions_estimated",
        "training_sessions",
        "estimated <@ ARRAY['duration_seconds', 'distance_m']::text[]",
    )

    create_user_table(
        "recorded_sets",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("exercise_id", sa.Uuid(), nullable=False),
        sa.Column("set_type", sa.Text(), nullable=False),
        sa.Column("reps", sa.Integer(), nullable=True),
        sa.Column("duration_seconds", sa.Integer(), nullable=True),
        sa.Column("distance_m", sa.Numeric(), nullable=True),
        sa.Column("load_kg", sa.Numeric(), nullable=True),
        sa.Column("effort", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "recorded_sets_session",
        "recorded_sets",
        "training_sessions",
        ["session_id", "user_id"],
        ["id", "user_id"],
        ondelete="CASCADE",
    )
    op.create_foreign_key(
        "recorded_sets_exercise",
        "recorded_sets",
        "exercises",
        ["exercise_id", "user_id"],
        ["id", "user_id"],
        ondelete="CASCADE",
    )
    op.create_check_constraint(
        "recorded_sets_set_type", "recorded_sets", "set_type IN ('warm_up', 'working')"
    )
    op.create_check_constraint("recorded_sets_reps", "recorded_sets", "reps >= 0")
    op.create_check_constraint(
        "recorded_sets_duration", "recorded_sets", "duration_seconds >= 0"
    )
    op.create_check_constraint(
        "recorded_sets_distance", "recorded_sets", "distance_m >= 0"
    )
    op.create_check_constraint("recorded_sets_load", "recorded_sets", "load_kg >= 0")
    op.create_check_constraint(
        "recorded_sets_effort", "recorded_sets", "effort BETWEEN 1 AND 10"
    )
    # At most one of reps, seconds and metres; which one is the service's rule.
    op.create_check_constraint(
        "recorded_sets_one_amount",
        "recorded_sets",
        "num_nonnulls(reps, duration_seconds, distance_m) <= 1",
    )
    op.create_index(
        "uq_recorded_sets_position",
        "recorded_sets",
        ["session_id", "position"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.create_index(
        "ix_recorded_sets_exercise", "recorded_sets", ["user_id", "exercise_id"]
    )

    for table, columns in (
        ("exercises", "name, load_convention, unit, measured_by"),
        (
            "training_sessions",
            "activity_type, duration_seconds, distance_m, effort, note, estimated,"
            " deleted_at",
        ),
        (
            "recorded_sets",
            # Sets are replaced, never edited in place: an edit soft-deletes
            # them and inserts the new list.
            "deleted_at",
        ),
    ):
        op.execute(f"REVOKE UPDATE, DELETE, TRUNCATE ON {table} FROM koach_app")
        op.execute(f"GRANT UPDATE ({columns}) ON {table} TO koach_app")

    # Personal-record goals (T16) name an exercise of the same User. No goal
    # names one yet: T16's release refuses personal-record goals, so this
    # validates no rows and the running release is unaffected.
    op.create_foreign_key(
        "goals_exercise",
        "goals",
        "exercises",
        ["exercise_id", "user_id"],
        ["id", "user_id"],
        ondelete="CASCADE",
    )
    op.create_index("ix_goals_exercise_id", "goals", ["exercise_id"])

    _seed_existing_users()


def _seed_existing_users() -> None:
    """Give every User the seed list in their units, as their own audited write."""
    connection = op.get_bind()
    users = connection.execute(
        sa.text(
            "SELECT u.id, coalesce(p.units, 'us') FROM users u"
            " LEFT JOIN profiles p ON p.user_id = u.id AND p.deleted_at IS NULL"
        )
    ).all()
    insert = sa.text(
        "INSERT INTO exercises"
        " (id, user_id, name, load_convention, unit, measured_by, seed_key)"
        " VALUES (:id, :user_id, :name, :load_convention, :unit, :measured_by,"
        " :seed_key)"
        " ON CONFLICT DO NOTHING"
    )
    for user_id, units in users:
        # The audit trigger needs an actor; the User is their own (ADR 0005).
        connection.execute(
            sa.text(
                "SELECT set_config('koach.user_id', :u, true),"
                " set_config('koach.source', 'person', true),"
                " set_config('koach.agent_id', '', true),"
                " set_config('koach.interface', 'web', true),"
                " set_config('koach.request_id', 'migration-0015', true)"
            ),
            {"u": str(user_id)},
        )
        connection.execute(
            insert,
            [
                {
                    "id": uuid4(),
                    "user_id": user_id,
                    "name": seed.name,
                    "load_convention": seed.load_convention,
                    "unit": seed_unit(units),
                    "measured_by": seed.measured_by,
                    "seed_key": seed.seed_key,
                }
                for seed in SEED_EXERCISES
            ],
        )


def downgrade() -> None:
    """Migrations are forward-only (constitution 6.5)."""
    raise NotImplementedError("Koach migrations are forward-only")
