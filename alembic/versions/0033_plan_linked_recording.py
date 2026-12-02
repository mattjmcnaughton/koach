"""Plan-linked recording (T73).

Revision ID: 0033
Revises: 0032
Create Date: 2026-12-02

Expand only. The release still running between migrate and deploy writes none
of the new columns, which stay null, and never states a time and a distance on
one set, so the looser check below accepts everything it writes.

- `recorded_sets.set_target_id`: the set target a recorded set answers, so plan
  and actual compare per set. Nullable; `ON DELETE SET NULL (set_target_id)`
  keeps the set (and its `user_id`) if the target row is ever hard-deleted.
  Targets are only soft-deleted at runtime; the outcome stays the only link
  from a plan item to its session.
- `set_targets.pace_min_s_per_km`, `pace_max_s_per_km` (both or neither, min at
  most max) and `label` (warm-up, rep, jog, cool-down), so a run plan can say
  "4 × 1 mi @ 7:35–7:45 with 2:00 jogs".
- `recorded_sets_one_amount` is loosened: reps still stand alone, but a set
  may now state a time and a distance together, so a run segment knows its
  pace. Old rows all pass the new check.
- Every User gets the seeded **Run** exercise (measured by distance), whose
  set targets are a run plan's segments. `ON CONFLICT DO NOTHING` skips a
  User who already has one named Run or seeded `run`.

Grants: koach_app already inserts and selects every column of both tables
(table-level INSERT, SELECT); none of the new columns is ever updated, so no
UPDATE is granted. `entry_goals` keeps SELECT, INSERT and UPDATE
(`deleted_at`) from 0032: replacing a session's goals (`PUT
/api/entries/{id}/goals`, Finish's Counts toward) only soft-deletes and
inserts link rows, which those grants cover; this migration re-asserts the
column grant so a database missing it is brought in line.
"""

from collections.abc import Sequence
from uuid import uuid4

import sqlalchemy as sa

from alembic import op
from koach.seeds.exercises import SEED_EXERCISES, seed_unit

revision: str = "0033"
down_revision: str | Sequence[str] | None = "0032"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add the per-set link, target paces and labels, and the Run exercise."""
    op.add_column("recorded_sets", sa.Column("set_target_id", sa.Uuid(), nullable=True))
    # The key a User-scoped reference needs, as the other workout tables have.
    op.create_unique_constraint(
        "uq_set_targets_id_user_id", "set_targets", ["id", "user_id"]
    )
    # A column list on SET NULL (Postgres 15+) leaves `user_id` alone.
    op.execute(
        "ALTER TABLE recorded_sets ADD CONSTRAINT recorded_sets_set_target"
        " FOREIGN KEY (set_target_id, user_id) REFERENCES set_targets (id, user_id)"
        " ON DELETE SET NULL (set_target_id)"
    )
    op.create_index(
        "ix_recorded_sets_set_target_id", "recorded_sets", ["set_target_id"]
    )
    op.drop_constraint("recorded_sets_one_amount", "recorded_sets", type_="check")
    op.create_check_constraint(
        "recorded_sets_one_amount",
        "recorded_sets",
        "reps IS NULL OR (duration_seconds IS NULL AND distance_m IS NULL)",
    )

    op.add_column(
        "set_targets", sa.Column("pace_min_s_per_km", sa.Numeric(), nullable=True)
    )
    op.add_column(
        "set_targets", sa.Column("pace_max_s_per_km", sa.Numeric(), nullable=True)
    )
    op.add_column("set_targets", sa.Column("label", sa.Text(), nullable=True))
    for name, condition in (
        (
            "pace",
            "(pace_min_s_per_km IS NULL) = (pace_max_s_per_km IS NULL)"
            " AND pace_min_s_per_km > 0 AND pace_min_s_per_km <= pace_max_s_per_km",
        ),
        ("label", "label IN ('warm_up', 'rep', 'jog', 'cool_down')"),
    ):
        op.create_check_constraint(f"set_targets_{name}", "set_targets", condition)

    op.execute("GRANT UPDATE (deleted_at) ON entry_goals TO koach_app")
    _seed_run()


def _seed_run() -> None:
    """Give every User the Run exercise in their units, as their own write."""
    (run,) = [seed for seed in SEED_EXERCISES if seed.seed_key == "run"]
    connection = op.get_bind()
    users = connection.execute(
        sa.text(
            "SELECT u.id, coalesce(p.units, 'us') FROM users u"
            " LEFT JOIN profiles p ON p.user_id = u.id AND p.deleted_at IS NULL"
        )
    ).all()
    for user_id, units in users:
        # The audit trigger needs an actor; the User is their own (ADR 0005).
        connection.execute(
            sa.text(
                "SELECT set_config('koach.user_id', :u, true),"
                " set_config('koach.source', 'person', true),"
                " set_config('koach.agent_id', '', true),"
                " set_config('koach.interface', 'web', true),"
                " set_config('koach.request_id', 'migration-0033', true)"
            ),
            {"u": str(user_id)},
        )
        connection.execute(
            sa.text(
                "INSERT INTO exercises"
                " (id, user_id, name, load_convention, unit, measured_by, seed_key)"
                " VALUES (:id, :user_id, :name, :load_convention, :unit,"
                " :measured_by, :seed_key)"
                " ON CONFLICT DO NOTHING"
            ),
            {
                "id": uuid4(),
                "user_id": user_id,
                "name": run.name,
                "load_convention": run.load_convention,
                "unit": seed_unit(units),
                "measured_by": run.measured_by,
                "seed_key": run.seed_key,
            },
        )


def downgrade() -> None:
    """Migrations are forward-only (constitution 6.5)."""
    raise NotImplementedError("Koach migrations are forward-only")
