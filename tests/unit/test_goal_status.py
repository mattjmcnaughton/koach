"""Goal status: every worked example in TDD 7.2, as a parametrized test.

Expected values are worked out by hand from the table, not from the code. Each
goal started Mon 2 Nov 2026 and is read as of Sat 28 Nov unless a row says
otherwise. Weeks: 2-8, 9-15, 16-22 and 23-29 Nov.
"""

from datetime import date, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest

from koach.domain.goal_status import (
    DayValue,
    GoalRule,
    SetFact,
    goal_status,
    latest_per_day,
    personal_records,
)
from koach.domain.measurements import metric_value
from koach.domain.units import to_metric


def nov(day: int) -> date:
    return date(2026, 11, day)


STARTED = nov(2)
SAT = nov(28)
DEADLIFT, PULL_UP, ASSISTED = uuid4(), uuid4(), uuid4()

DEADLIFT_140 = GoalRule(
    "reach", "at_least", Decimal(140), STARTED, end_date=date(2027, 1, 31)
)
PULL_UP_GOAL = GoalRule("reach", "at_least", Decimal(0), STARTED)
FIVE_K = GoalRule("reach", "at_most", Decimal(25), STARTED)
LONGEST_RUN = GoalRule("reach", "at_least", Decimal("21.1"), STARTED)
BODY_WEIGHT = GoalRule(
    "keep", "between", Decimal(75), STARTED, threshold_high=Decimal(78)
)
BODY_WEIGHT_LB = GoalRule(
    "keep",
    "between",
    to_metric(Decimal(165), "lb"),
    STARTED,
    threshold_high=to_metric(Decimal(172), "lb"),
)
BODY_WEIGHT_TO_29 = GoalRule(
    "keep", "between", Decimal(75), STARTED, threshold_high=Decimal(78),
    end_date=nov(29),
)  # fmt: skip
WAIST = GoalRule("keep", "at_most", Decimal(86), STARTED)


def kg(value: str | int) -> Decimal:
    return Decimal(value)


def lb(value: str) -> Decimal:
    return to_metric(Decimal(value), "lb")


def sets(*rows: tuple) -> list[DayValue]:
    """Deadlift sets as (day, load kg, reps, warm-up), read for >= 1 rep."""
    return personal_records(
        [SetFact(nov(d), DEADLIFT, load, reps, warm) for d, load, reps, warm in rows],
        DEADLIFT,
        1,
    )


def weigh_ins(*rows: tuple) -> list[DayValue]:
    """Weigh-ins in the log's order, as (day, kg) or (day, kg, estimated)."""
    return latest_per_day([DayValue(nov(d), kg(v), *rest) for d, v, *rest in rows])


def values(*rows: tuple[int, str]) -> list[DayValue]:
    return [DayValue(nov(d), Decimal(v)) for d, v in rows]


EARLIER = [(9, kg("132.5"), 3, False), (23, kg("137.5"), 1, False)]


# A keep goal ending Sun 29 Nov, read on Tue 1 Dec: one value a week, each on
# the week's Thursday, or none.
def weekly(*weeks: str | None) -> list[DayValue]:
    return [
        DayValue(nov(5) + timedelta(weeks=i), Decimal(v))
        for i, v in enumerate(weeks)
        if v is not None
    ]


DEC_1 = date(2026, 12, 1)
FEB_1 = date(2027, 2, 1)

# (goal, series, as of, state, deciding value's day and value or None, estimated)
CASES = [
    pytest.param(DEADLIFT_140, sets(), SAT, "not_yet", None, False,
                 id="deadlift, no sets since 2 Nov"),
    pytest.param(DEADLIFT_140, sets(*EARLIER), SAT, "not_yet",
                 (nov(23), kg("137.5")), False, id="deadlift, best 137.5"),
    pytest.param(DEADLIFT_140, sets(*EARLIER, (26, kg(140), 1, True)), SAT,
                 "not_yet", (nov(23), kg("137.5")), False,
                 id="deadlift, 140 x 1 as a warm-up"),
    pytest.param(DEADLIFT_140, sets(*EARLIER, (26, kg("142.5"), None, False)),
                 SAT, "not_yet", (nov(23), kg("137.5")), False,
                 id="deadlift, 142.5 with reps not recorded"),
    pytest.param(DEADLIFT_140, sets(*EARLIER, (26, kg(140), 1, False)), SAT,
                 "reached", (nov(26), kg(140)), False,
                 id="deadlift, 140 x 1 working set"),
    pytest.param(DEADLIFT_140, sets(*EARLIER, (26, lb("310"), 1, False)), SAT,
                 "reached", (nov(26), kg("140.61363470")), False,
                 id="deadlift, 310 lb is 140.6136 kg"),
    pytest.param(DEADLIFT_140, sets(*EARLIER, (26, lb("305"), 1, False)), SAT,
                 "not_yet", (nov(26), kg("138.34567285")), False,
                 id="deadlift, 305 lb is 138.3457 kg"),
    pytest.param(DEADLIFT_140, sets(*EARLIER), FEB_1, "not_reached_by",
                 (nov(23), kg("137.5")), False, id="deadlift, as of 1 Feb"),
    pytest.param(DEADLIFT_140,
                 personal_records([SetFact(date(2026, 10, 20), DEADLIFT, kg(145), 1)],
                                  DEADLIFT, 1),
                 SAT, "not_yet", None, False, id="deadlift, before it started"),
    pytest.param(PULL_UP_GOAL,
                 personal_records([SetFact(nov(20), ASSISTED, kg(20), 5)] * 5,
                                  PULL_UP, 1),
                 SAT, "not_yet", None, False, id="pull-up, assisted is another"),
    pytest.param(PULL_UP_GOAL,
                 personal_records([SetFact(nov(20), PULL_UP, None, 3)], PULL_UP, 1),
                 SAT, "not_yet", None, False, id="pull-up, added load unknown"),
    pytest.param(PULL_UP_GOAL,
                 personal_records([SetFact(nov(20), PULL_UP, kg(0), 1)], PULL_UP, 1),
                 SAT, "reached", (nov(20), kg(0)), False,
                 id="pull-up, 1 rep at 0 added"),
    pytest.param(FIVE_K, values((8, "26.5"), (15, "25.4")), SAT, "not_yet",
                 (nov(15), Decimal("25.4")), False, id="5 km, best 25.4"),
    pytest.param(FIVE_K, values((8, "26.5"), (15, "25.4"), (22, "24.8")), SAT,
                 "reached", (nov(22), Decimal("24.8")), False, id="5 km, 24.8"),
    pytest.param(LONGEST_RUN, values(), SAT, "not_yet", None, False,
                 id="longest run, a session but no goal value"),
    pytest.param(BODY_WEIGHT, weigh_ins((26, "76.4")), SAT, "holding",
                 (nov(26), kg("76.4")), False, id="body weight 76.4"),
    pytest.param(BODY_WEIGHT, weigh_ins((27, "78.0")), SAT, "holding",
                 (nov(27), kg("78.0")), False, id="body weight 78.0, the edge"),
    pytest.param(BODY_WEIGHT, weigh_ins((27, "77.9"), (27, "78.3")), SAT,
                 "slipped", (nov(27), kg("78.3")), False,
                 id="body weight, the day's latest weigh-in"),
    pytest.param(BODY_WEIGHT, weigh_ins((17, "78.6"), (21, "77.5")), SAT,
                 "holding", (nov(21), kg("77.5")), False,
                 id="body weight, a slip early in a held week"),
    pytest.param(BODY_WEIGHT, weigh_ins((10, "76.0")), SAT, "not_known",
                 (nov(10), kg("76.0")), False, id="body weight, last 10 Nov"),
    pytest.param(BODY_WEIGHT, weigh_ins(), SAT, "not_known", None, False,
                 id="body weight, no weigh-in ever"),
    pytest.param(BODY_WEIGHT, weigh_ins((28, "74.6", True)), SAT, "slipped",
                 (nov(28), kg("74.6")), True, id="body weight, an estimate"),
    pytest.param(BODY_WEIGHT_LB,
                 [DayValue(nov(27), metric_value("body_weight", Decimal(172), "lb"))],
                 SAT, "holding",
                 (nov(27), lb("172")), False, id="body weight 165 to 172 lb"),
    pytest.param(BODY_WEIGHT_TO_29, weekly("76.8", None, "77.2", "77.9"), DEC_1,
                 "kept", None, False, id="kept, 3 of 4 weeks"),
    pytest.param(BODY_WEIGHT_TO_29, weekly("76.8", None, "78.4", "77.9"), DEC_1,
                 "not_kept", None, False, id="not kept, 3 of 4 weeks"),
    pytest.param(BODY_WEIGHT_TO_29, weekly(), DEC_1, "not_known", None, False,
                 id="not known, 0 of 4 weeks"),
    pytest.param(WAIST, values((20, "85")), SAT, "holding",
                 (nov(20), Decimal(85)), False, id="waist 85 on 20 Nov"),
    pytest.param(WAIST, values((10, "85")), SAT, "not_known",
                 (nov(10), Decimal(85)), False, id="waist, last value 10 Nov"),
]  # fmt: skip


@pytest.mark.parametrize(("rule", "series", "as_of", "state", "value", "approx"), CASES)
def test_worked_examples(rule, series, as_of, state, value, approx):
    status = goal_status(rule, series, as_of)
    assert status.state == state
    found = None if status.value is None else (status.value.day, status.value.value)
    assert found == value
    assert status.estimated is approx


def test_a_slipped_day_marks_its_week_slipped_so_far():
    status = goal_status(BODY_WEIGHT, weigh_ins((27, "77.9"), (27, "78.3")), SAT)
    assert [w.state for w in status.weeks] == [
        "not_recorded", "not_recorded", "not_recorded", "slipped",
    ]  # fmt: skip


def test_the_latest_day_decides_a_week():
    status = goal_status(BODY_WEIGHT, weigh_ins((17, "78.6"), (21, "77.5")), SAT)
    week = status.weeks[2]
    assert (week.first, week.state, week.value) == (
        nov(16),
        "held",
        DayValue(nov(21), kg("77.5")),
    )


@pytest.mark.parametrize(
    ("series", "recorded"),
    [
        (weekly("76.8", None, "77.2", "77.9"), 3),
        (weekly("76.8", None, "78.4", "77.9"), 3),
        (weekly(), 0),
    ],
)
def test_after_the_window_counts_weeks_recorded(series, recorded):
    status = goal_status(BODY_WEIGHT_TO_29, series, DEC_1)
    assert (status.weeks_recorded, status.weeks_total) == (recorded, 4)


def test_a_removed_goal_is_read_as_of_the_day_before():
    removed = GoalRule("reach", "at_most", Decimal(25), STARTED, ended_on=nov(26))
    status = goal_status(removed, values((15, "25.4"), (26, "24.8")), SAT)
    assert (status.state, status.as_of) == ("not_yet", nov(25))
    assert status.value == DayValue(nov(15), Decimal("25.4"))


def test_season_shows_the_last_eight_weeks_clipped_to_the_window():
    # Started Thu 1 Oct, ended Sun 6 Dec: weeks from Mon 28 Sep, ten in all.
    rule = GoalRule(
        "keep", "at_most", Decimal(86), date(2026, 10, 1), end_date=date(2026, 12, 6)
    )
    status = goal_status(rule, [DayValue(date(2026, 10, 2), Decimal(85))], DEC_1)
    assert (status.weeks_recorded, status.weeks_total) == (1, 10)
    assert len(status.weeks) == 8
    assert status.weeks[0].first == date(2026, 10, 12)
    assert status.weeks[-1].first == nov(30)
    # The first week is clipped to start on the goal's first day.
    whole = goal_status(rule, [], date(2026, 10, 4))
    assert (whole.weeks[0].first, whole.weeks[0].last) == (
        date(2026, 10, 1),
        date(2026, 10, 4),
    )


@pytest.mark.parametrize(
    ("series", "state", "value"),
    [
        # The 14 days ending Sat 28 Nov start on Sun 15 Nov.
        (values((15, "85")), "holding", (nov(15), Decimal(85))),
        (values((14, "85")), "not_known", (nov(14), Decimal(85))),
    ],
)
def test_a_keep_goal_reads_the_last_fourteen_days(series, state, value):
    status = goal_status(WAIST, series, SAT)
    assert (status.state, status.value) == (state, DayValue(*value))


def test_the_earliest_day_that_meets_a_reach_goal_decides_it():
    status = goal_status(FIVE_K, values((22, "24.8"), (26, "24.5")), SAT)
    assert (status.state, status.value) == ("reached", DayValue(nov(22), kg("24.8")))


def test_the_end_date_itself_is_still_inside_the_window():
    assert goal_status(DEADLIFT_140, [], date(2027, 1, 31)).state == "not_yet"
    on_29 = goal_status(BODY_WEIGHT_TO_29, weekly(None, None, None, "77.9"), nov(29))
    assert on_29.state == "holding"


def test_a_personal_record_needs_the_goals_reps():
    days = personal_records(
        [SetFact(nov(9), DEADLIFT, kg(150), 3), SetFact(nov(9), DEADLIFT, kg(140), 5)],
        DEADLIFT,
        5,
    )
    assert days == [DayValue(nov(9), kg(140))]


def test_a_keep_goal_removed_the_day_it_started_has_no_weeks():
    removed = GoalRule("keep", "at_most", Decimal(86), nov(4), ended_on=nov(4))
    status = goal_status(removed, [], SAT)
    assert (status.weeks, status.weeks_total) == ((), 0)
