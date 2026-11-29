"""Where a program's slots fall: TDD R2 5.5's worked example, Q10 and Q11 (T48).

Expected dates are worked out by hand from a calendar: Mon 7 Dec 2026 is a
Monday, so a 4-week program with Upper A on Monday and Lower A on Thursday
plans 7, 10, 14, 17, 21, 24, 28 and 31 Dec.
"""

from datetime import date
from uuid import UUID, uuid4

from koach.domain.programs import Slot, place, planned_id, slot_date, week_one

UPPER, LOWER = uuid4(), uuid4()


def _program(weeks: int = 4) -> list[Slot]:
    return [
        Slot(uuid4(), week, weekday, 0, template)
        for week in range(1, weeks + 1)
        for weekday, template in ((1, UPPER), (4, LOWER))
    ]


def _dates(placed) -> list[tuple[int, int, UUID]]:
    return [(p.on.month, p.on.day, p.slot.template_id) for p in placed]


def test_the_worked_example_plans_eight_workouts_over_four_weeks():
    placed = place(_program(), date(2026, 12, 7))
    assert [p.left_out for p in placed] == [None] * 8
    assert [(p.on.day, p.slot.week) for p in placed] == [
        (7, 1),
        (10, 1),
        (14, 2),
        (17, 2),
        (21, 3),
        (24, 3),
        (28, 4),
        (31, 4),
    ]
    assert [p.slot.template_id for p in placed] == [UPPER, LOWER] * 4


def test_started_on_a_wednesday_week_one_is_that_monday_and_monday_is_left_out():
    # Q10 default: Wed 9 Dec's week starts Mon 7 Dec; Mon 7 Dec is before it.
    assert week_one(date(2026, 12, 9)) == date(2026, 12, 7)
    placed = place(_program(), date(2026, 12, 9))
    assert [(p.on.day, p.left_out) for p in placed][:3] == [
        (7, "before_start"),
        (10, None),
        (14, None),
    ]
    # The last week still ends where week 4 does, not a week later.
    assert placed[-1].on == date(2026, 12, 31)


def test_started_on_a_sunday_only_that_sunday_is_in_week_one():
    # Sun 13 Dec: week 1 is 7 to 13 Dec, so both of its slots are left out.
    placed = place(_program(2), date(2026, 12, 13))
    assert [(p.on.day, p.left_out) for p in placed] == [
        (7, "before_start"),
        (10, "before_start"),
        (14, None),
        (17, None),
    ]


def test_a_slot_on_an_off_day_is_left_out_and_the_start_date_itself_is_kept():
    # Q11 default: Thu 17 Dec is off. Mon 7 Dec is the start, so it is kept.
    placed = place(_program(), date(2026, 12, 7), off_days={date(2026, 12, 17)})
    reasons = {p.on.day: p.left_out for p in placed}
    assert reasons[17] == "off_day"
    assert reasons[7] is None
    assert sum(r is None for r in reasons.values()) == 7


def test_a_slot_whose_template_was_removed_is_left_out():
    placed = place(_program(1), date(2026, 12, 7), live_templates={UPPER})
    assert [p.left_out for p in placed] == [None, "template_removed"]


def test_a_day_with_two_slots_keeps_their_order_and_sunday_is_day_seven():
    a, b = uuid4(), uuid4()
    slots = [Slot(uuid4(), 1, 7, 1, b), Slot(uuid4(), 1, 7, 0, a)]
    placed = place(slots, date(2026, 12, 7))
    assert [p.slot.template_id for p in placed] == [a, b]
    assert slot_date(date(2026, 12, 7), 1, 7) == date(2026, 12, 13)


def test_a_planned_workouts_id_is_fixed_by_its_run_and_slot():
    run = uuid4()
    slot = Slot(uuid4(), 2, 4, 0, LOWER)
    same_place = Slot(uuid4(), 2, 4, 0, UPPER)
    assert planned_id(run, slot) == planned_id(run, same_place)
    assert planned_id(run, slot) != planned_id(uuid4(), slot)
    assert planned_id(run, slot) != planned_id(run, Slot(slot.id, 2, 4, 1, LOWER))
