"""The weekly review's habit hits follow Matt's streak rule (T77, plan 4.6)."""

from datetime import date, timedelta

from koach.domain.habit_progress import Reading
from koach.domain.recent_record import RecordedPeriod, mark_of
from koach.domain.weekly_review import PeriodHit, hit_of, hit_rate, plan_state

MON = date(2026, 11, 30)
SUN = MON + timedelta(days=6)
THU = MON + timedelta(days=3)
OLD = date(2026, 11, 1)


def _period(first: date, last: date, state: str, **reading) -> RecordedPeriod:
    found = Reading(state, **reading)  # ty: ignore[invalid-argument-type]
    return RecordedPeriod(first, last, mark_of(found), found)


def _days(states: list[str], today: date, off=frozenset()) -> list[PeriodHit]:
    found = []
    for i, state in enumerate(states):
        day = MON + timedelta(days=i)
        # A check-in: reached on Yes, not_reached on No, not_recorded unanswered.
        answer = {"reached": True, "not_reached": False}.get(state)
        p = _period(day, day, state, answer=answer)
        found.append(PeriodHit(day, day, hit_of(p, today, off, OLD)))
    return found


def test_an_off_day_neither_breaks_nor_counts_and_an_unrecorded_day_misses():
    # Creatine reached Mon–Wed, off Thu, reached Fri; read on Sunday.
    off = _days(["reached"] * 3 + ["off", "reached"], SUN)
    assert [p.hit for p in off] == ["reached"] * 3 + ["off", "reached"]
    assert hit_rate(off) == (4, 4)
    # Thursday not recorded instead, and Saturday answered No: both misses,
    # kept apart so not recorded is never shown as a failure.
    gap = _days(["reached"] * 3 + ["not_recorded", "reached", "not_reached"], SUN)
    assert [p.hit for p in gap][3:] == ["not_recorded", "reached", "missed"]
    assert hit_rate(gap) == (4, 6)


def test_today_counts_only_once_reached_and_later_days_are_not_judged():
    hits = _days(["reached"] * 3 + ["not_recorded", "not_recorded"], THU)
    assert [p.hit for p in hits][3:] == ["in_progress", "upcoming"]
    assert hit_rate(hits) == (3, 3)
    assert hit_rate(_days(["reached"] * 4, THU)) == (4, 4)


def test_staying_under_a_limit_is_reached_only_once_the_period_ends():
    # "At most 2 drinks": 1 so far today reads on target, but the day can
    # still go over, so it isn't a hit yet; yesterday's is.
    today = _period(THU, THU, "on_target", value=1, entries=1)
    assert hit_of(today, THU, frozenset(), OLD) == "in_progress"
    yesterday = _period(MON, MON, "on_target", value=1, entries=1)
    assert hit_of(yesterday, THU, frozenset(), OLD) == "reached"
    over = _period(MON, MON, "over", value=3, entries=3)
    assert hit_of(over, THU, frozenset(), OLD) == "missed"


def test_a_value_with_nothing_to_judge_it_is_never_a_miss():
    # No target: three meals logged is recorded, not "not reached".
    untargeted = _period(MON, MON, "recorded", value=3, entries=3)
    assert hit_of(untargeted, SUN, frozenset(), OLD) == "recorded"
    # Protein short with a meal lacking portions: the gap could close it.
    unknown = _period(MON, MON, "in_progress", value=120, entries=2, gaps={"meal": 1})
    assert hit_of(unknown, SUN, frozenset(), OLD) == "recorded"
    assert hit_rate([PeriodHit(MON, MON, "recorded")]) == (0, 0)


def test_a_week_habit_skips_a_week_of_off_days_and_the_week_before_it_started():
    week = _period(MON, SUN, "not_recorded")
    every_day = frozenset(MON + timedelta(days=i) for i in range(7))
    later = date(2026, 12, 9)
    assert hit_of(week, later, every_day, OLD) == "off"
    assert hit_of(week, later, every_day - {SUN}, OLD) == "not_recorded"
    # Started on the Sunday: that week isn't judged at all.
    assert hit_of(week, later, frozenset(), SUN) is None
    # A period the habit doesn't run in has no hit.
    assert hit_of(RecordedPeriod(MON, SUN, None, None), later, every_day, OLD) is None


def test_an_unrecorded_past_plan_is_never_skipped():
    assert plan_state(None, MON, SUN) == "unrecorded"
    assert plan_state(None, SUN, SUN) == "planned"
    assert plan_state("skipped", MON, SUN) == "skipped"
