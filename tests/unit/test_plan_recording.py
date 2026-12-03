"""Expanding a plan into sets and suggesting its outcome (T73), with no database."""

from decimal import Decimal
from uuid import uuid4

import pytest

from koach.domain.plan_recording import (
    ChangeError,
    PlannedExercise,
    SetChange,
    apply,
    describe,
    expand,
    suggest,
)
from koach.domain.set_targets import SetTarget
from koach.domain.training import SetValues, Split
from koach.services.templates import per_km

BENCH, CHINS, RUN = uuid4(), uuid4(), uuid4()


def _plan():
    warm = SetTarget(set_type="warm_up", reps_min=5, reps_max=5, load_kg=Decimal(40))
    five = SetTarget(reps_min=5, reps_max=5, load_kg=Decimal(80))
    range_ = SetTarget(reps_min=4, reps_max=6, load_kind="absolute", load_kg=Decimal(0))
    return expand(
        [
            PlannedExercise(
                BENCH, "reps", [(uuid4(), warm), (uuid4(), five), (uuid4(), five)]
            ),
            PlannedExercise(CHINS, "reps", [(uuid4(), range_)]),
        ],
        {},
    )


def _answered(planned, made):
    return {target: values for _, values, target in made if target is not None}


def test_as_planned_is_done_and_leaves_a_range_unknown():
    planned = _plan()
    made = apply(planned, [])
    assert [v.reps for _, v, _ in made] == [5, 5, 5, None]
    assert describe(planned[3], made[3][1]).unknown == ("reps",)
    assert suggest(planned, _answered(planned, made)).outcome == "done"


def test_a_short_working_set_or_a_removed_one_is_partly_done_but_a_warm_up_is_not():
    planned = _plan()
    short = apply(planned, [SetChange(BENCH, 3, reps=4)])
    (miss,) = suggest(planned, _answered(planned, short)).misses
    assert (miss.number, miss.kind, miss.planned, miss.actual) == (3, "reps", 5, 4)
    gone = apply(planned, [SetChange(BENCH, 2, remove=True)])
    assert [m.kind for m in suggest(planned, _answered(planned, gone)).misses] == [
        "not_done"
    ]
    warm = apply(planned, [SetChange(BENCH, 1, reps=3)])
    assert suggest(planned, _answered(planned, warm)).outcome == "done"


def test_reps_inside_a_range_are_stated_and_outside_it_changed():
    planned = _plan()
    inside = describe(planned[3], SetValues(reps=6, load_kg=Decimal(0)))
    outside = describe(planned[3], SetValues(reps=3, load_kg=Decimal(0)))
    assert (inside.stated, inside.changed) == (("reps",), ())
    assert (outside.stated, outside.changed) == ((), ("reps",))
    # Three reps is a known miss of the 4–6 range.
    made = apply(planned, [SetChange(CHINS, 1, reps=3)])
    assert suggest(planned, _answered(planned, made)).outcome == "partly_done"


def test_an_added_set_goes_after_its_exercise_and_decides_nothing():
    planned = _plan()
    made = apply(planned, [SetChange(BENCH, reps=8, load_kg=Decimal(60))])
    assert [(e, t is None) for e, _, t in made][3] == (BENCH, True)
    assert suggest(planned, _answered(planned, made)).outcome == "done"


@pytest.mark.parametrize(
    "change",
    [SetChange(BENCH, 4, reps=5), SetChange(BENCH, 2), SetChange(BENCH, remove=True)],
)
def test_a_change_that_does_not_fit_the_plan_is_refused(change):
    with pytest.raises(ChangeError):
        apply(_plan(), [change])


def test_only_a_timed_segment_slower_than_its_range_misses_its_pace():
    mile = Decimal("1609.344")
    # 7:30–8:00/mi, stored per km as the API stores it.
    rep = SetTarget(
        distance_m=mile,
        pace_min_s_per_km=per_km(Decimal(450), "mi"),
        pace_max_s_per_km=per_km(Decimal(480), "mi"),
        label="rep",
    )
    jog = SetTarget(duration_seconds=120, label="jog")
    planned = expand(
        [PlannedExercise(RUN, "distance", [(uuid4(), rep), (uuid4(), jog)])], {}
    )
    untimed = apply(planned, [])
    # An untimed rep is never "on pace" and never a miss.
    assert suggest(planned, _answered(planned, untimed)).outcome == "done"
    # Exactly the slowest pace of the range is on pace; a second slower is not.
    limit = apply(planned, [SetChange(RUN, 1, duration_seconds=480)])
    assert suggest(planned, _answered(planned, limit)).outcome == "done"
    slow = apply(planned, [SetChange(RUN, 1, duration_seconds=481)])
    (miss,) = suggest(planned, _answered(planned, slow)).misses
    assert (miss.kind, miss.actual) == ("pace", Decimal("298.9"))
    # A jog, even a working one, decides nothing: skipping it is still done.
    skipped = apply(planned, [SetChange(RUN, 2, remove=True)])
    assert suggest(planned, _answered(planned, skipped)).outcome == "done"


def test_a_steady_runs_splits_judge_its_pace_and_a_short_last_split_does_not():
    mile = Decimal("1609.344")
    # 5 mi @ 8:45–9:15/mi, its only target.
    steady = SetTarget(
        distance_m=5 * mile,
        pace_min_s_per_km=per_km(Decimal(525), "mi"),
        pace_max_s_per_km=per_km(Decimal(555), "mi"),
        label="rep",
    )
    planned = expand([PlannedExercise(RUN, "distance", [(uuid4(), steady)])], {})
    made = apply(planned, [SetChange(RUN, 1, duration_seconds=5 * 540)])
    answered = _answered(planned, made)

    def splits(*seconds, last=None):
        found = [Split(s, mile) for s in seconds]
        return found + ([Split(last[0], last[1])] if last else [])

    # Every mile inside the range, and a slow 0.2 mi left over: done.
    on = splits(540, 540, 540, 540, 555, last=(150, Decimal("321.8688")))
    assert suggest(planned, answered, on).outcome == "done"
    # The average (9:00) is inside the range, but mile 4 ran 9:20: a miss
    # naming that split, though the session's own time is on pace.
    slow = splits(530, 530, 540, 560, 540)
    (miss,) = suggest(planned, answered, slow).misses
    assert (miss.kind, miss.split, miss.actual) == ("pace", 4, Decimal("348.0"))
    assert suggest(planned, answered).outcome == "done"
    # Splits replace the rep's own pace: a 9:20 average with every mile on
    # pace is done (the miles say so; the 5 mi total was mistyped).
    averaged = _answered(
        planned, apply(planned, [SetChange(RUN, 1, duration_seconds=5 * 560)])
    )
    assert suggest(planned, averaged, splits(540, 540, 540, 540, 540)).outcome == "done"
    # With splits, an unknown whole time still judges by them.
    untimed = _answered(planned, apply(planned, []))
    assert suggest(planned, untimed, slow).misses[0].split == 4


def test_splits_do_not_judge_a_run_with_jogs_between_reps():
    mile = Decimal("1609.344")
    rep = SetTarget(
        distance_m=mile,
        pace_min_s_per_km=per_km(Decimal(450), "mi"),
        pace_max_s_per_km=per_km(Decimal(480), "mi"),
        label="rep",
    )
    jog = SetTarget(duration_seconds=120, label="jog")
    planned = expand(
        [PlannedExercise(RUN, "distance", [(uuid4(), rep), (uuid4(), jog)])], {}
    )
    made = apply(planned, [SetChange(RUN, 1, duration_seconds=470)])
    # A slow mile split here spans the jog, so only the rep's own time judges.
    slow = [Split(470, mile), Split(600, mile)]
    assert suggest(planned, _answered(planned, made), slow).outcome == "done"
