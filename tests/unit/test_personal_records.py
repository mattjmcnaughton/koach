"""Personal records from recorded working sets (TRN-8, TDD 7).

Each case is built so a plausible wrong rule gives a different answer: a
warm-up heavier than any working set, an unknown load beside a known one, and
a session whose best set is lighter than its weakest set.
"""

from datetime import date
from decimal import Decimal

from koach.domain.personal_records import (
    DatedSet,
    LoadForRecord,
    LongestRecord,
    OneRepMaxRecord,
    RepRecord,
    SetRecord,
    personal_records,
)
from koach.domain.training import SetValues

MON, WED, FRI = date(2026, 11, 23), date(2026, 11, 25), date(2026, 11, 27)
D = Decimal


def _set(session, day, **values) -> DatedSet:
    return DatedSet(session, day, SetValues(**values))


def test_reps_records_skip_warm_ups_and_unknown_values():
    sets = [
        # A warm-up heavier than everything: never a record.
        _set("a", MON, set_type="warm_up", reps=5, load_kg=D(200)),
        _set("a", MON, reps=5, load_kg=D(100)),
        _set("a", MON, reps=5, load_kg=D(100)),
        _set("a", MON, reps=5, load_kg=D(100)),
        # Unknown load beside known reps: no record, and it spoils the set record.
        _set("b", WED, reps=8, load_kg=None),
        _set("b", WED, reps=3, load_kg=D(110)),
        _set("c", FRI, reps=1, load_kg=D(120)),
        _set("c", FRI, reps=10, load_kg=D(80)),
    ]
    records = personal_records("reps", "total", sets)
    # 120 × 31/30 = 124.00; 100 × 35/30 = 116.67; 110 × 33/30 = 121.00.
    assert records.one_rep_max == OneRepMaxRecord(D("124.00"), FRI)
    assert records.reps == [
        RepRecord(1, D(120), FRI),
        RepRecord(3, D(110), WED),
        RepRecord(5, D(100), MON),
        RepRecord(8, D(80), FRI),  # the 10-rep set reaches 8 too
        RepRecord(10, D(80), FRI),
    ]
    # Only session a has every working set known; c's sets are 2 × 1 at 80.
    assert records.sets == [
        SetRecord(3, 5, D(100), MON),
        SetRecord(2, 1, D(80), FRI),
    ]
    assert records.longest is None and records.load_for == []


def test_bodyweight_plus_has_records_on_added_load_but_no_estimate():
    sets = [
        _set("a", MON, reps=8, load_kg=D(0)),  # Bodyweight
        _set("b", WED, reps=5, load_kg=D(10)),
    ]
    records = personal_records("reps", "bodyweight_plus", sets)
    assert records.one_rep_max is None
    assert records.reps[0] == RepRecord(1, D(10), WED)
    assert RepRecord(8, D(0), MON) in records.reps


def test_a_farmers_carry_has_its_longest_set_and_heaviest_load_for_a_distance():
    sets = [
        _set("a", MON, distance_m=D(60), load_kg=D(24)),
        _set("a", MON, distance_m=D(40), load_kg=D(32)),
        _set("b", WED, distance_m=D(100), load_kg=None),  # longest, load unknown
        _set("b", WED, set_type="warm_up", distance_m=D(200), load_kg=D(40)),
        _set("c", FRI, distance_m=None, load_kg=D(50)),  # unknown distance
    ]
    records = personal_records("distance", "per_hand", sets)
    assert records.longest == LongestRecord(D(100), WED)
    assert records.load_for == [
        LoadForRecord(D(20), D(32), MON),
        LoadForRecord(D(40), D(32), MON),
        LoadForRecord(D(60), D(24), MON),
    ]
    assert records.one_rep_max is None and records.reps == []


def test_a_plank_counts_seconds_and_a_tie_keeps_the_first_date():
    sets = [
        _set("a", MON, duration_seconds=45),
        _set("b", WED, duration_seconds=45),
        _set("c", FRI, duration_seconds=30, load_kg=D(10)),
    ]
    records = personal_records("time", "bodyweight_plus", sets)
    assert records.longest == LongestRecord(D(45), MON)
    assert records.load_for == [LoadForRecord(D(30), D(10), FRI)]


def test_a_session_with_a_missed_rep_has_no_set_record():
    # A failed attempt at 0 reps beside a set of 5: never "2 × 0".
    sets = [
        _set("a", MON, reps=0, load_kg=D(100)),
        _set("a", MON, reps=5, load_kg=D(100)),
    ]
    records = personal_records("reps", "total", sets)
    assert records.sets == []
    assert [r.reps for r in records.reps] == [1, 3, 5]
