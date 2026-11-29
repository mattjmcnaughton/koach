"""Seasons, goals, systems, habits, habit targets and check-ins (T16, TDD 5.2).

Revision ID: 0009
Revises: 0007
Create Date: 2026-11-29

Additive only: the release still running between migrate and deploy reads and
writes none of these tables, and no existing table or function changes.

Every table is User data, made with `create_user_table`, so Delete all my
data's cascade removes it. Each child names its parent through a composite
`(parent_id, user_id)` foreign key, so the database keeps a goal, its systems,
their habits, and each habit's targets and check-ins with one owner.

Rules the database holds (constitution 3.4, U14):
- at most one current season per User: a partial unique index;
- a goal's kind, reading and threshold combine only as 5.2 allows (D18);
- a habit's measure, matcher and parameter combine only as the matcher table in
  5.2 allows (D1);
- one live habit target per habit and date, and one live check-in per habit and
  period: partial unique indexes.

`goals.exercise_id` gets its foreign key to `exercises` with T13, which creates
that table; until then the service refuses every personal-record goal.

Grants: new tables get `koach_app`'s default SELECT, INSERT, UPDATE, DELETE.
Nothing here is hard-deleted (D2), so `koach_app` loses DELETE and TRUNCATE on
every table, and may update only the columns that can change: a goal's kind,
end date and reading are fixed once added (SEA-2f), as are a habit's period and
measure, so it cannot update those, and a check-in keeps its source when its
answer changes (ADR 0008).
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op
from koach.migrations import create_user_table

revision: str = "0009"
down_revision: str | Sequence[str] | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_NOTHING_ELSE = "nutrient IS NULL AND food_label IS NULL AND measurement_kind IS NULL"

# Each matcher with exactly its own parameter set (TDD 5.2, the matcher table).
_HABIT_MEASURE = f"""
    (measure = 'check_in' AND matcher IS NULL AND activity_type IS NULL
        AND {_NOTHING_ELSE})
    OR (matcher = 'training' AND measure = 'count' AND {_NOTHING_ELSE})
    OR (matcher IN ('reflections', 'meals') AND measure = 'count'
        AND activity_type IS NULL AND {_NOTHING_ELSE})
    OR (matcher = 'nutrient' AND measure = 'amount' AND nutrient IS NOT NULL
        AND activity_type IS NULL AND food_label IS NULL
        AND measurement_kind IS NULL)
    OR (matcher = 'food_label' AND measure = 'amount' AND food_label IS NOT NULL
        AND activity_type IS NULL AND nutrient IS NULL
        AND measurement_kind IS NULL)
    OR (matcher = 'measurement' AND measure = 'amount'
        AND measurement_kind IS NOT NULL AND activity_type IS NULL
        AND nutrient IS NULL AND food_label IS NULL)
"""

# The goal kinds and readings 5.2 allows (D18).
_GOAL_READING = """
    (reads = 'personal_record' AND kind = 'reach' AND direction = 'at_least'
        AND exercise_id IS NOT NULL AND reps IS NOT NULL AND unit IS NULL)
    OR (reads = 'body_weight' AND exercise_id IS NULL AND reps IS NULL
        AND unit IS NULL)
    OR (reads = 'goal_values' AND exercise_id IS NULL AND reps IS NULL
        AND unit IS NOT NULL AND btrim(unit) <> '')
"""


def _started_and_ended() -> list[sa.Column]:
    return [
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("started_on", sa.Date(), nullable=False),
        sa.Column("ended_on", sa.Date(), nullable=True),
    ]


def _created_at() -> sa.Column:
    return sa.Column(
        "created_at",
        sa.DateTime(timezone=True),
        nullable=False,
        server_default=sa.func.now(),
    )


def _owned_by(table: str, parent: str, column: str) -> None:
    """A foreign key to the parent row of the same User, and the key it needs."""
    op.create_foreign_key(
        f"{table}_{parent.rstrip('s')}",
        table,
        parent,
        [column, "user_id"],
        ["id", "user_id"],
        ondelete="CASCADE",
    )
    op.create_index(f"ix_{table}_{column}", table, [column])


def _grant_updates(table: str, columns: str) -> None:
    op.execute(f"REVOKE UPDATE, DELETE, TRUNCATE ON {table} FROM koach_app")
    op.execute(f"GRANT UPDATE ({columns}) ON {table} TO koach_app")


def upgrade() -> None:
    """Create the season tables, their rules and koach_app's grants."""
    create_user_table(
        "seasons",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("starts_on", sa.Date(), nullable=False),
        sa.Column("ends_on", sa.Date(), nullable=True),
        sa.Column(
            "is_current", sa.Boolean(), nullable=False, server_default=sa.false()
        ),
        _created_at(),
    )
    op.create_unique_constraint("uq_seasons_id_user_id", "seasons", ["id", "user_id"])
    op.create_check_constraint("seasons_name", "seasons", "btrim(name) <> ''")
    op.create_check_constraint(
        "seasons_dates", "seasons", "ends_on IS NULL OR ends_on >= starts_on"
    )
    # At most one current season per User (SEA-1, U14).
    op.create_index(
        "uq_seasons_current",
        "seasons",
        ["user_id"],
        unique=True,
        postgresql_where=sa.text("is_current AND deleted_at IS NULL"),
    )

    create_user_table(
        "goals",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("season_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("identity", sa.Text(), nullable=True),
        *_started_and_ended(),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=True),
        sa.Column("reads", sa.Text(), nullable=False),
        sa.Column("exercise_id", sa.Uuid(), nullable=True),
        sa.Column("reps", sa.Integer(), nullable=True),
        sa.Column("unit", sa.Text(), nullable=True),
        sa.Column("direction", sa.Text(), nullable=False),
        sa.Column("threshold", sa.Numeric(), nullable=False),
        sa.Column("threshold_high", sa.Numeric(), nullable=True),
        _created_at(),
    )
    op.create_unique_constraint("uq_goals_id_user_id", "goals", ["id", "user_id"])
    _owned_by("goals", "seasons", "season_id")
    op.create_check_constraint("goals_title", "goals", "btrim(title) <> ''")
    op.create_check_constraint("goals_kind", "goals", "kind IN ('reach', 'keep')")
    op.create_check_constraint(
        "goals_reads",
        "goals",
        "reads IN ('personal_record', 'body_weight', 'goal_values')",
    )
    op.create_check_constraint(
        "goals_direction", "goals", "direction IN ('at_least', 'at_most', 'between')"
    )
    op.create_check_constraint("goals_reading", "goals", _GOAL_READING)
    op.create_check_constraint("goals_reps", "goals", "reps IS NULL OR reps >= 1")
    op.create_check_constraint(
        "goals_between",
        "goals",
        "(direction = 'between') = (threshold_high IS NOT NULL)"
        " AND (threshold_high IS NULL OR threshold_high > threshold)"
        " AND (direction <> 'between' OR kind = 'keep')",
    )
    # Loads and body weight are kilograms; goal values are in their own unit.
    op.create_check_constraint(
        "goals_threshold_kg", "goals", "reads = 'goal_values' OR threshold >= 0"
    )
    op.create_check_constraint(
        "goals_end_date", "goals", "end_date IS NULL OR end_date >= started_on"
    )

    create_user_table(
        "systems",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("goal_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("when_where", sa.Text(), nullable=True),
        *_started_and_ended(),
        _created_at(),
    )
    op.create_unique_constraint("uq_systems_id_user_id", "systems", ["id", "user_id"])
    _owned_by("systems", "goals", "goal_id")
    op.create_check_constraint("systems_title", "systems", "btrim(title) <> ''")

    create_user_table(
        "habits",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("system_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("cue", sa.Text(), nullable=True),
        *_started_and_ended(),
        sa.Column("period", sa.Text(), nullable=False),
        sa.Column("measure", sa.Text(), nullable=False),
        sa.Column("matcher", sa.Text(), nullable=True),
        sa.Column("activity_type", sa.Text(), nullable=True),
        sa.Column("nutrient", sa.Text(), nullable=True),
        sa.Column("food_label", sa.Text(), nullable=True),
        sa.Column("measurement_kind", sa.Text(), nullable=True),
        _created_at(),
    )
    op.create_unique_constraint("uq_habits_id_user_id", "habits", ["id", "user_id"])
    _owned_by("habits", "systems", "system_id")
    op.create_check_constraint("habits_title", "habits", "btrim(title) <> ''")
    op.create_check_constraint("habits_period", "habits", "period IN ('day', 'week')")
    op.create_check_constraint(
        "habits_measure_kind", "habits", "measure IN ('check_in', 'count', 'amount')"
    )
    op.create_check_constraint(
        "habits_matcher_kind",
        "habits",
        "matcher IN ('training', 'reflections', 'meals', 'nutrient',"
        " 'food_label', 'measurement')",
    )
    op.create_check_constraint(
        "habits_activity_type",
        "habits",
        "activity_type IN ('strength', 'ride', 'run', 'walk', 'ruck', 'other')",
    )
    op.create_check_constraint(
        "habits_nutrient",
        "habits",
        "nutrient IN ('calories', 'protein', 'carbs', 'fat')",
    )
    op.create_check_constraint(
        "habits_food_label",
        "habits",
        "food_label IN ('vegetable', 'fruit', 'whole_grain', 'legume',"
        " 'ultra_processed')",
    )
    op.create_check_constraint(
        "habits_measurement_kind", "habits", "measurement_kind IN ('steps', 'sleep')"
    )
    op.create_check_constraint("habits_measure", "habits", _HABIT_MEASURE)

    create_user_table(
        "habit_targets",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("habit_id", sa.Uuid(), nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("value", sa.Numeric(), nullable=True),
        sa.Column("direction", sa.Text(), nullable=True),
        sa.Column("tolerance", sa.Numeric(), nullable=True),
        _created_at(),
    )
    _owned_by("habit_targets", "habits", "habit_id")
    op.create_check_constraint(
        "habit_targets_direction",
        "habit_targets",
        "direction IN ('at_least', 'at_most', 'about')",
    )
    op.create_check_constraint(
        "habit_targets_value",
        "habit_targets",
        "(value IS NULL) = (direction IS NULL) AND (value IS NULL OR value >= 0)",
    )
    op.create_check_constraint(
        "habit_targets_tolerance",
        "habit_targets",
        "(direction = 'about') = (tolerance IS NOT NULL)"
        " AND (tolerance IS NULL OR tolerance >= 0)",
    )
    # One live target per habit and date (SEA-4, D2).
    op.create_index(
        "uq_habit_targets_from",
        "habit_targets",
        ["habit_id", "effective_from"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    create_user_table(
        "check_ins",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("habit_id", sa.Uuid(), nullable=False),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("answer", sa.Boolean(), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("agent_id", sa.Text(), nullable=True),
        _created_at(),
    )
    _owned_by("check_ins", "habits", "habit_id")
    op.create_check_constraint(
        "check_ins_source", "check_ins", "source IN ('person', 'agent', 'device')"
    )
    op.create_check_constraint(
        "check_ins_agent_id", "check_ins", "(source = 'agent') = (agent_id IS NOT NULL)"
    )
    # One live answer per habit and period (SEA-5, U14).
    op.create_index(
        "uq_check_ins_period",
        "check_ins",
        ["habit_id", "period_start"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )

    _grant_updates("seasons", "name, starts_on, ends_on, is_current")
    _grant_updates("goals", "title, identity, ended_on")
    _grant_updates("systems", "title, when_where, ended_on")
    _grant_updates("habits", "title, cue, system_id, ended_on")
    _grant_updates("habit_targets", "value, direction, tolerance")
    _grant_updates("check_ins", "answer, deleted_at")


def downgrade() -> None:
    """Migrations are forward-only (constitution 6.5)."""
    raise NotImplementedError("Koach migrations are forward-only")
