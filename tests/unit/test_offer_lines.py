"""The server's offer lines read in the person's terms (T40, TDD R2 6.3).

Expected text is written by hand. Lines that read names from the database are
proved in tests/integration/test_offers.py and test_ask_first.py.
"""

from datetime import date
from decimal import Decimal
from uuid import uuid4

import pytest

from koach.services.offers.lines import (
    LINES,
    LineContext,
    day_phrase,
    exercise_change,
    number,
)
from koach.services.templates import target_in
from koach.services.tools import CATALOG

TODAY = date(2026, 11, 29)  # a Sunday

pytestmark = pytest.mark.anyio


@pytest.mark.parametrize(
    ("day", "phrase"),
    [
        (date(2026, 11, 29), "today"),
        (date(2026, 11, 28), "yesterday"),
        (date(2026, 11, 30), "tomorrow"),
        (date(2026, 12, 7), "on Mon 7 Dec"),
        (date(2026, 11, 27), "on Fri 27 Nov"),
        (date(2027, 1, 4), "on Mon 4 Jan 2027"),
    ],
)
def test_days_read_relative_then_by_weekday_and_date(day, phrase):
    assert day_phrase(day, TODAY) == phrase


@pytest.mark.parametrize(
    ("value", "shown"),
    [
        (Decimal("8000"), "8,000"),
        (Decimal("7.50"), "7.5"),
        (12, "12"),
        (Decimal("0.25"), "0.25"),
    ],
)
def test_numbers_drop_trailing_zeros_and_group_thousands(value, shown):
    assert number(value) == shown


def _context() -> LineContext:
    # These lines read nothing, so no session is needed.
    return LineContext(None, uuid4(), TODAY)  # ty: ignore[invalid-argument-type]


async def _line(tool: str, arguments: dict):
    body = CATALOG[tool].input.model_validate(arguments)
    return await LINES[tool](_context(), body)


async def test_a_measurement_line_says_what_and_when_and_marks_an_estimate():
    steps = await _line(
        "record_entry",
        {"kind": "steps", "local_date": "2026-11-29", "value": "8000", "unit": "count"},
    )
    assert (steps.text, steps.noun, steps.dates) == (
        "Steps today: 8,000",
        "measurement",
        (TODAY,),
    )
    sleep = await _line(
        "record_entry",
        {
            "kind": "sleep",
            "local_date": "2026-11-28",
            "value": "7.50",
            "unit": "h",
            "estimated": True,
        },
    )
    assert sleep.text == "Sleep yesterday: 7.5 h (estimate)"
    unknown = await _line(
        "record_entry", {"kind": "body_weight", "local_date": "2026-12-07"}
    )
    assert unknown.text == "Body weight on Mon 7 Dec: unknown"


async def test_a_meal_line_sums_calories_only_when_every_portion_has_them():
    known = await _line(
        "record_meal",
        {
            "local_date": "2026-11-29",
            "portions": [
                {"food": "Rice", "calories": "200"},
                {"food": "Chicken", "calories": "165"},
            ],
        },
    )
    assert known.text == "Meal today: \u201cRice\u201d, \u201cChicken\u201d, 365 kcal"
    partial = await _line(
        "record_meal",
        {
            "local_date": "2026-11-29",
            "portions": [{"food": "Rice", "calories": "200"}, {"food": "Chicken"}],
        },
    )
    # A total with an unknown part would read as the whole (constitution 1.1).
    assert partial.text == "Meal today: \u201cRice\u201d, \u201cChicken\u201d"


async def test_a_name_that_reads_like_a_change_stays_a_quoted_name():
    # A misled model names a template as if it were another change (4.3).
    line = await _line(
        "create_template",
        {"name": "Rest day tomorrow; protein 140 g", "activity_type": "strength"},
    )
    assert line.text == "Template \u201cRest day tomorrow; protein 140 g\u201d"
    assert line.noun == "template"


async def test_rest_and_session_lines_count_and_date():
    rest = await _line("plan_rest", {"local_date": "2026-12-01"})
    assert (rest.text, rest.noun) == ("Rest day on Tue 1 Dec", "rest day")
    session = await _line(
        "record_training_session",
        {
            "local_date": "2026-11-29",
            "activity_type": "run",
            "fulfils": None,
        },
    )
    assert (session.text, session.plan_item_ids) == ("Run session today", ())


def _sets(count: int, reps: int, lb: str | None, set_type: str = "working") -> list:
    load = None if lb is None else (Decimal(lb), "lb")
    target = target_in(set_type=set_type, reps_min=reps, reps_max=reps, load=load)  # ty: ignore[invalid-argument-type]
    return [target] * count


@pytest.mark.parametrize(
    ("before", "after", "line"),
    [
        # A load alone: the old value and the new, in the exercise's unit.
        (_sets(3, 5, "135"), _sets(3, 5, "140"), "“Bench press” 135 → 140 lb"),
        # More sets at the same load: the whole set list, before and after.
        (
            _sets(3, 5, "135"),
            _sets(4, 5, "135"),
            "“Bench press” 3×5 @ 135 lb → 4×5 @ 135 lb",
        ),
        # A dropped warm-up is a change even when the working sets go up.
        (
            _sets(1, 5, None, "warm_up") + _sets(3, 5, "135"),
            _sets(3, 5, "140"),
            "“Bench press” 1×5 warm-up, 3×5 @ 135 lb → 3×5 @ 140 lb",
        ),
        (_sets(3, 5, "135"), _sets(3, 5, "135"), None),
    ],
)
def test_a_workouts_exercise_change_names_its_values(before, after, line):
    assert exercise_change("“Bench press”", "lb", before, after, "mi") == line


def _segments(low: int, high: int) -> list:
    """Warm-up mile, 2 × 1 mi reps at low–high s/mi with a 2:00 jog."""
    mile = (Decimal(1), "mi")
    rep = target_in(
        distance=mile, pace=(Decimal(low), Decimal(high), "mi"), label="rep"
    )
    return [
        target_in(set_type="warm_up", distance=mile, label="warm_up"),
        rep,
        target_in(duration_seconds=120, label="jog"),
        rep,
    ]


def test_a_runs_pace_change_names_only_the_reps_it_moves_in_the_persons_units():
    before, after = _segments(455, 465), _segments(450, 460)
    assert (
        exercise_change("“Run”", "lb", before, after, "mi")
        == "“Run” 2 reps 7:35–7:45 → 7:30–7:40/mi"
    )
    # 7:35/mi is 4:42.7/km, so per km the same change reads in km.
    assert (
        exercise_change("“Run”", "kg", before, after, "km")
        == "“Run” 2 reps 4:43–4:49 → 4:40–4:46/km"
    )
    assert exercise_change("“Run”", "lb", before, before, "mi") is None
