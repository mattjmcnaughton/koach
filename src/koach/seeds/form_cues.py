"""Koach's form cues for each seed exercise: a few short, safe reminders.

Hand-written and reviewed here, keyed by `seed_key`, and read at request time,
so improving a cue reaches everyone who hasn't set their own. A person's own
list on their exercise (`exercises.form_cues`) replaces these whole; an
exercise they added themselves has none until they write some.

Each cue is an external reminder for a lifter who already knows the movement,
not coaching for pain or injury: no cue tells anyone to push through
discomfort.
"""

from typing import Final

FORM_CUES: Final[dict[str, tuple[str, ...]]] = {
    # Legs
    "back_squat": (
        "Brace before you descend",
        "Knees track over toes",
        "Drive through midfoot",
    ),
    "front_squat": (
        "Elbows high, bar on the shoulders",
        "Stay upright as you sit down",
        "Drive up through midfoot",
    ),
    "goblet_squat": (
        "Hold the weight against your chest",
        "Sit between your heels",
        "Knees track over toes",
    ),
    "deadlift": (
        "Bar over midfoot, close to the shins",
        "Brace and take the slack out",
        "Push the floor away, hips and shoulders rise together",
    ),
    "romanian_deadlift": (
        "Soft knees, push the hips back",
        "Bar stays close to the legs",
        "Stop before the back rounds",
    ),
    "hip_thrust": (
        "Chin tucked, ribs down",
        "Drive through the heels",
        "Squeeze the glutes at the top, don't arch",
    ),
    "leg_press": (
        "Lower back stays on the pad",
        "Knees track over toes",
        "Don't lock the knees at the top",
    ),
    "leg_curl": (
        "Hips stay down on the pad",
        "Curl smoothly, no swinging",
        "Control the way back",
    ),
    "leg_extension": (
        "Knee lines up with the machine's pivot",
        "Squeeze at the top",
        "Lower under control",
    ),
    "standing_calf_raise": (
        "Full stretch at the bottom",
        "Rise onto the big toe",
        "Pause at the top",
    ),
    "bulgarian_split_squat": (
        "Most of the weight on the front foot",
        "Front knee tracks over toes",
        "Lower straight down, stay tall",
    ),
    "walking_lunge": (
        "Long enough step to stay balanced",
        "Front knee tracks over toes",
        "Push through the front heel",
    ),
    # Push
    "bench_press": (
        "Shoulder blades back and down",
        "Feet planted, bar to mid-chest",
        "Press up and slightly back",
    ),
    "overhead_press": (
        "Squeeze glutes, ribs down",
        "Bar path straight, head through at the top",
        "Forearms vertical",
    ),
    "triceps_pushdown": (
        "Elbows pinned to your sides",
        "Lock out fully",
        "Control the way up",
    ),
    "incline_dumbbell_press": (
        "Shoulder blades back on the bench",
        "Elbows slightly in from the shoulders",
        "Press up over the shoulders",
    ),
    "dumbbell_shoulder_press": (
        "Ribs down, don't lean back",
        "Press up and slightly in",
        "Lower to shoulder height under control",
    ),
    "lateral_raise": (
        "Slight bend in the elbows",
        "Lead with the elbows, up to shoulder height",
        "Lower slowly, no swinging",
    ),
    "push_up": (
        "Body in one straight line",
        "Elbows about 45° from the body",
        "Chest to just above the floor",
    ),
    "dip": (
        "Shoulders down, away from the ears",
        "Lower only as far as the shoulders allow",
        "Lock out at the top",
    ),
    # Pull
    "barbell_row": (
        "Hinge and brace, back flat",
        "Pull the bar to the lower ribs",
        "Lower under control",
    ),
    "lat_pulldown": (
        "Chest up, slight lean back",
        "Pull elbows down to your sides",
        "Control the way up",
    ),
    "seated_cable_row": (
        "Sit tall, don't rock",
        "Pull elbows back past the body",
        "Let the shoulders reach forward under control",
    ),
    "face_pull": (
        "Rope to forehead height",
        "Pull the hands apart past the ears",
        "Elbows high",
    ),
    "dumbbell_row": (
        "Flat back, supported on the bench",
        "Pull the elbow toward the hip",
        "Don't twist the torso",
    ),
    "dumbbell_curl": (
        "Elbows stay at your sides",
        "No swinging",
        "Lower slowly all the way",
    ),
    "pull_up": (
        "Start from a dead hang, shoulders engaged",
        "Pull elbows down toward the ribs",
        "Chin over the bar, lower under control",
    ),
    "chin_up": (
        "Start from a dead hang, shoulders engaged",
        "Pull the chest to the bar",
        "Lower under control",
    ),
    # Core
    "kettlebell_swing": (
        "Hinge, don't squat",
        "Snap the hips, arms just guide",
        "Bell floats to chest height",
    ),
    "hanging_leg_raise": (
        "Shoulders engaged, no swinging",
        "Curl the pelvis up",
        "Lower slowly",
    ),
    # Time or distance
    "suitcase_carry": (
        "Stand tall, don't lean toward the weight",
        "Shoulders level",
        "Short, steady steps",
    ),
    "farmers_carry": (
        "Stand tall, shoulders back",
        "Grip hard",
        "Short, steady steps",
    ),
    "plank": (
        "Elbows under the shoulders",
        "Squeeze glutes, ribs down",
        "Straight line from head to heels",
    ),
    "side_plank": (
        "Elbow under the shoulder",
        "Hips up in line with the body",
        "Stack the feet or stagger them",
    ),
    "run": (
        "Relaxed shoulders",
        "Land under your hips",
        "Quick, light steps",
    ),
    "ruck": (
        "Pack high and snug",
        "Stand tall, slight forward lean",
        "Short, steady steps",
    ),
}
