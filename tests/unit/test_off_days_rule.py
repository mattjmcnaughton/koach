"""Which dates are off: a date's own row beats the weekly rule applying then."""

from datetime import date

from koach.domain.off_days import WeeklyRule, is_off, off_dates, span

SUNDAYS = WeeklyRule(date(2026, 12, 2), frozenset({7}))
NONE_FROM_9TH = WeeklyRule(date(2026, 12, 9), frozenset())


def test_a_rule_applies_from_its_start_until_a_later_one():
    rules = [NONE_FROM_9TH, SUNDAYS]  # in any order
    days = span(date(2026, 11, 29), date(2026, 12, 13))
    # 29 Nov is before the rule; 13 Dec is after it was cleared.
    assert off_dates(days, {}, rules) == {date(2026, 12, 6)}


def test_a_dates_own_row_beats_the_rule_either_way():
    sunday, monday = date(2026, 12, 6), date(2026, 12, 7)
    assert is_off(sunday, False, [SUNDAYS]) is False
    assert is_off(monday, True, [SUNDAYS]) is True
    assert is_off(sunday, None, [SUNDAYS]) is True
    assert is_off(monday, None, []) is False
