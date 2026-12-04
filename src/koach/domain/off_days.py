"""Which dates are off days: one-off dates and weekly off days (T42).

A weekly rule names weekdays (1 = Monday) that are off days from the date it
was set, until a later rule replaces it; dates before it keep the rule that
applied then (constitution 1.7). A date's own row beats the rule: an off row
makes any date off, and an ordinary row makes a weekly off day an ordinary
date, such as a Sunday the person trains on anyway.
"""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta


@dataclass(frozen=True)
class WeeklyRule:
    starts_on: date
    weekdays: frozenset[int]


def rule_on(day: date, rules: Sequence[WeeklyRule]) -> WeeklyRule | None:
    """The rule applying on `day`: the latest that starts on or before it."""
    applying = [r for r in rules if r.starts_on <= day]
    return max(applying, key=lambda r: r.starts_on) if applying else None


def weekly_on(day: date, rules: Sequence[WeeklyRule]) -> bool:
    """Whether the weekly rule makes `day` an off day."""
    rule = rule_on(day, rules)
    return rule is not None and day.isoweekday() in rule.weekdays


def is_off(day: date, own: bool | None, rules: Sequence[WeeklyRule]) -> bool:
    """`own` is the date's row, off or ordinary, or None without one."""
    return own if own is not None else weekly_on(day, rules)


def off_dates(
    days: Collection[date], own: Mapping[date, bool], rules: Sequence[WeeklyRule]
) -> frozenset[date]:
    return frozenset(d for d in days if is_off(d, own.get(d), rules))


def span(start: date, end: date) -> list[date]:
    return [start + timedelta(days=i) for i in range((end - start).days + 1)]
