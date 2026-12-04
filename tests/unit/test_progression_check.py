"""The progression check: code decides step, hold, repeat or deload.

Expected verdicts come from Matt's thresholds, worked by hand. All data is
synthetic.
"""

from decimal import Decimal

import pytest

from koach.domain.progression_check import (
    LiftSet,
    average_pace,
    lift_check,
    run_check,
)

MILE = Decimal("1609.344")
# 255 lb is 115.66605435 kg.
SQUAT = Decimal("115.66605435")


def _sets(*reps: int, load=SQUAT) -> list[LiftSet]:
    return [LiftSet(5, SQUAT, r, load) for r in reps]


@pytest.mark.parametrize(
    ("effort", "verdict"),
    [(None, "step"), (7, "step"), (8, "step"), (9, "hold"), (10, "repeat")],
)
def test_a_lift_with_every_rep_hit_steps_up_to_effort_8(effort, verdict):
    assert lift_check(_sets(5, 5, 5), effort).verdict == verdict


def test_a_missed_rep_repeats_and_a_second_miss_in_a_row_deloads():
    assert lift_check(_sets(5, 5, 4), 7).verdict == "repeat"
    assert lift_check(_sets(5, 4, 4), 9, missed_before=True).verdict == "deload"
    # Every rep hit after a miss steps again.
    assert lift_check(_sets(5, 5, 5), 7, missed_before=True).verdict == "step"


def test_a_lighter_load_or_an_unknown_rep_count_is_a_miss():
    assert lift_check(_sets(5, 5, 5, load=SQUAT - 2), 7).verdict == "repeat"
    assert lift_check([LiftSet(5, SQUAT, None, SQUAT)], 7).verdict == "repeat"


# 7:45–8:00/mi in seconds per km.
TEMPO = (Decimal(465) * 1000 / MILE, Decimal(480) * 1000 / MILE)


def _average(*seconds: int):
    return average_pace([(s, MILE) for s in seconds])


@pytest.mark.parametrize(
    ("effort", "verdict"),
    [(None, "hold"), (6, "step"), (7, "step"), (8, "hold"), (10, "hold")],
)
def test_a_run_in_range_steps_at_effort_7_or_lower(effort, verdict):
    assert run_check(_average(472, 469, 476, 475), TEMPO, effort).verdict == verdict


def test_one_slow_rep_with_the_average_in_range_still_steps():
    # The review's tempo: 7:52, 7:49, 7:56, 8:04 averages 7:55.
    assert run_check(_average(472, 469, 476, 484), TEMPO, 7).verdict == "step"
    # An average slower than 8:00 holds, whatever the effort.
    assert run_check(_average(478, 481, 482, 484), TEMPO, 5).verdict == "hold"


def test_a_shorter_last_split_counts_by_its_distance():
    # 8 min for 1 mi, then 1:30 for 0.2 mi (7:30/mi): 7:55/mi over 1.2 mi.
    average = average_pace([(480, MILE), (90, MILE / 5)])
    assert average is not None
    assert round(average * MILE / 1000) == 475


def test_an_unknown_time_leaves_the_pace_unknown():
    average = average_pace([(472, MILE), (None, MILE)])
    assert run_check(average, TEMPO, 6).verdict == "unknown"
