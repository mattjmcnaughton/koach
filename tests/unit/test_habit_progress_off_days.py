"""Off days in habit progress: every row of TDD R2 5.2's table (PLAN-9, SEA-11).

Expected values are worked out by hand from the table, not from the code. Read
on Mon 7 Dec 2026, the day after the week of Mon 30 Nov ends, so the week is
judged as ended: "judged as usual" means 0 / 2 is not reached.
"""

from datetime import date, timedelta
from decimal import Decimal

import pytest

from koach.domain.habit_progress import (
    DayTotalFact,
    HabitRule,
    Log,
    TrainingFact,
    habit_progress,
)
from koach.domain.recent_record import recent_record
from koach.domain.seasons import Target

MON, WED, FRI, SUN = (date(2026, 11, 30) + timedelta(days=n) for n in (0, 2, 4, 6))
TODAY = date(2026, 12, 7)
WEEK = [MON + timedelta(days=n) for n in range(7)]

STEPS = HabitRule("day", "amount", "measurement", measurement_kind="steps")
STEPS_WEEK = HabitRule("week", "amount", "measurement", measurement_kind="steps")
STRENGTH = HabitRule("week", "count", "training", activity_type="strength")
STRETCHED = HabitRule("day", "check_in")
AT_LEAST_8000 = Target(Decimal(8000), "at_least")
AT_LEAST_2 = Target(Decimal(2), "at_least")


def _day(log: Log, day: date = WED, rule: HabitRule = STEPS):
    return habit_progress(
        rule, day, day, target=AT_LEAST_8000, answer=True, log=log, today=TODAY
    )


def _week(log: Log, rule: HabitRule = STRENGTH, target: Target = AT_LEAST_2):
    return habit_progress(
        rule, MON, SUN, target=target, answer=None, log=log, today=TODAY
    )


def _strength(*days: date) -> list[TrainingFact]:
    return [TrainingFact(d, "strength") for d in days]


# (recorded, day habit's state on Wed, week habit's (value, state))
TABLE = {
    "Wed off, no steps": (
        Log(off_days={WED}), "off", (Decimal(0), "not_reached"),
    ),
    "Wed off, 4,100 steps": (
        Log(off_days={WED}, day_totals=[DayTotalFact(WED, "steps", Decimal(4100))]),
        "off", None,
    ),
    "a session on off day Wed, one on Fri": (
        Log(off_days={WED}, training=_strength(WED, FRI)),
        None, (Decimal(2), "reached"),
    ),
    "off Mon to Sun, no sessions": (
        Log(off_days=set(WEEK)), "off", (Decimal(0), "not_reached"),
    ),
}  # fmt: skip


@pytest.mark.parametrize(("log", "day", "week"), TABLE.values(), ids=TABLE.keys())
def test_each_row_of_the_off_day_table(log, day, week):
    if day is not None:
        reading = _day(log)
        assert reading.state == day
        # Off is not judged: no value, so nothing reads as reached or missed.
        assert reading.value is None
    if week is not None:
        reading = _week(log)
        assert (reading.value, reading.state) == week


def test_every_day_of_an_off_week_reads_off():
    log = Log(off_days=set(WEEK))
    assert {_day(log, d).state for d in WEEK} == {"off"}


def test_an_entry_on_an_off_day_stays_and_the_next_day_is_judged_as_usual():
    log = Log(
        off_days={WED},
        day_totals=[
            DayTotalFact(WED, "steps", Decimal(4100)),
            DayTotalFact(WED + timedelta(days=1), "steps", Decimal(9000)),
        ],
    )
    assert _day(log).state == "off"
    assert _day(log, WED + timedelta(days=1)).state == "reached"


def test_a_check_in_on_an_off_day_reads_off_even_when_answered():
    assert _day(Log(off_days={WED}), rule=STRETCHED).state == "off"


def test_a_weeks_steps_has_no_gap_for_its_off_day():
    # 9,000 on the six days other than Wed: 54,000, no day missing, so the
    # ended week is judged short of 56,000. Counting Wed as a gap would leave
    # it "in progress" (incomplete) instead.
    log = Log(
        off_days={WED},
        day_totals=[DayTotalFact(d, "steps", Decimal(9000)) for d in WEEK if d != WED],
    )
    reading = _week(log, STEPS_WEEK, Target(Decimal(56000), "at_least"))
    assert (reading.value, reading.gaps, reading.state) == (
        Decimal(54000),
        {},
        "not_reached",
    )
    # A full week of steps has no gap at all, off days or not.
    full = Log(day_totals=[DayTotalFact(d, "steps", Decimal(9000)) for d in WEEK])
    assert _week(full, STEPS_WEEK, Target(Decimal(56000), "at_least")).gaps == {}
    # So a fully recorded week is judged, not "in progress": 63,000 is within
    # about 63,000 ± 1,000, which an incomplete reading never is (D12).
    about = _week(full, STEPS_WEEK, Target(Decimal(63000), "about", Decimal(1000)))
    assert (about.incomplete, about.state) == (False, "on_target")
    # Without the off day, Wed is a gap.
    without = Log(day_totals=log.day_totals)
    assert _week(without, STEPS_WEEK, Target(Decimal(56000), "at_least")).gaps == {
        "day": 1
    }


def test_the_recent_record_marks_an_off_day_off():
    log = Log(
        off_days={WED},
        day_totals=[DayTotalFact(d, "steps", Decimal(9000)) for d in WEEK],
    )
    marks = [
        p.mark
        for p in recent_record(
            STEPS,
            SUN,
            started_on=MON,
            ended_on=None,
            target_on=lambda _: AT_LEAST_8000,
            answer_for=lambda _: None,
            log=log,
            today=TODAY,
        )
    ]
    assert marks == [
        "reached",
        "reached",
        "off",
        "reached",
        "reached",
        "reached",
        "reached",
    ]
