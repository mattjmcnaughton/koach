"""The exercise library every User starts with (D4, TRN-1, TDD 5.6).

The list lives in code and is copied into each User's own library, with the
unit taken from their preferred units (D8): lb for `us`, kg for `metric`.
`seed_key` names each row once per User, so a later seed run, such as a
migration adding an exercise here, adds only what a User lacks, even after
they renamed a seeded exercise.

Plain data: the migration that seeds existing Users imports it too.
"""

from typing import Final, NamedTuple

from koach.domain.training import LoadConvention, LoadUnit, MeasuredBy


class SeedExercise(NamedTuple):
    seed_key: str
    name: str
    load_convention: LoadConvention
    measured_by: MeasuredBy = "reps"


_TOTAL: Final = "total"
_PER_HAND: Final = "per_hand"
_BODYWEIGHT: Final = "bodyweight_plus"

SEED_EXERCISES: tuple[SeedExercise, ...] = (
    # Legs
    SeedExercise("back_squat", "Back squat", _TOTAL),
    SeedExercise("front_squat", "Front squat", _TOTAL),
    SeedExercise("goblet_squat", "Goblet squat", _TOTAL),
    SeedExercise("deadlift", "Deadlift", _TOTAL),
    SeedExercise("romanian_deadlift", "Romanian deadlift", _TOTAL),
    SeedExercise("hip_thrust", "Hip thrust", _TOTAL),
    SeedExercise("leg_press", "Leg press", _TOTAL),
    SeedExercise("leg_curl", "Leg curl", _TOTAL),
    SeedExercise("leg_extension", "Leg extension", _TOTAL),
    SeedExercise("standing_calf_raise", "Standing calf raise", _TOTAL),
    SeedExercise("bulgarian_split_squat", "Bulgarian split squat", _PER_HAND),
    SeedExercise("walking_lunge", "Walking lunge", _PER_HAND),
    # Push
    SeedExercise("bench_press", "Bench press", _TOTAL),
    SeedExercise("overhead_press", "Overhead press", _TOTAL),
    SeedExercise("triceps_pushdown", "Triceps pushdown", _TOTAL),
    SeedExercise("incline_dumbbell_press", "Incline dumbbell press", _PER_HAND),
    SeedExercise("dumbbell_shoulder_press", "Dumbbell shoulder press", _PER_HAND),
    SeedExercise("lateral_raise", "Lateral raise", _PER_HAND),
    SeedExercise("push_up", "Push-up", _BODYWEIGHT),
    SeedExercise("dip", "Dip", _BODYWEIGHT),
    # Pull
    SeedExercise("barbell_row", "Barbell row", _TOTAL),
    SeedExercise("lat_pulldown", "Lat pulldown", _TOTAL),
    SeedExercise("seated_cable_row", "Seated cable row", _TOTAL),
    SeedExercise("face_pull", "Face pull", _TOTAL),
    SeedExercise("dumbbell_row", "Dumbbell row", _PER_HAND),
    SeedExercise("dumbbell_curl", "Dumbbell curl", _PER_HAND),
    SeedExercise("pull_up", "Pull-up", _BODYWEIGHT),
    SeedExercise("chin_up", "Chin-up", _BODYWEIGHT),
    # Core
    SeedExercise("kettlebell_swing", "Kettlebell swing", _TOTAL),
    SeedExercise("hanging_leg_raise", "Hanging leg raise", _BODYWEIGHT),
    # Time or distance
    SeedExercise("suitcase_carry", "Suitcase carry", _TOTAL, "distance"),
    SeedExercise("farmers_carry", "Farmer's carry", _PER_HAND, "distance"),
    SeedExercise("plank", "Plank", _BODYWEIGHT, "time"),
    SeedExercise("side_plank", "Side plank", _BODYWEIGHT, "time"),
    # A run's segments: each set target is a warm-up, rep, jog or cool-down,
    # and a recorded segment may give its time with its distance (T73).
    SeedExercise("run", "Run", _BODYWEIGHT, "distance"),
    # A ruck: one set holds the pack weight, the time and, optionally, the
    # distance, like a run segment with a load (Matt, 1 Jan 2027).
    SeedExercise("ruck", "Ruck", _TOTAL, "distance"),
)


def seed_unit(units: str) -> LoadUnit:
    """The load unit seeded exercises take from the profile's units (D8)."""
    return "kg" if units == "metric" else "lb"
