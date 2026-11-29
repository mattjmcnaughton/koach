"""Estimate marks after a write (D10, constitution 1.5, TDD 5.3).

Expected marks are worked out by hand from the three rules.
"""

import pytest

from koach.domain.estimates import marks_after

# (current marks, written column -> value, marked by the writer, expected)
PERSON = [
    # The person's edit clears only the columns it sets.
    ({"calories", "protein"}, {"calories": 620}, (), {"protein"}),
    # Setting the same value the agent estimated still makes it the person's.
    ({"calories"}, {"calories": 650}, (), set()),
    # A column the person leaves alone keeps its mark.
    ({"calories"}, {"protein": 30}, (), {"calories"}),
    # A person never marks, even if asked to.
    (set(), {"calories": 650}, ("calories",), set()),
]
AGENT = [
    # The agent marks what it estimates.
    (set(), {"calories": 650, "protein": 30}, ("calories",), {"calories"}),
    # Writing the same value again without a mark never clears one.
    ({"calories"}, {"calories": 650}, (), {"calories"}),
    # Re-estimating keeps it marked.
    ({"calories"}, {"calories": 700}, ("calories",), {"calories"}),
    # The agent writing a value the person set leaves it unmarked unless marked.
    (set(), {"calories": 700}, (), set()),
    # A mark on a column the write does not set is ignored.
    (set(), {"protein": 30}, ("calories",), set()),
]
ABSENT = [
    # A value set to absent loses its mark, whoever writes it.
    ({"calories", "protein"}, {"calories": None}, (), True, {"protein"}),
    ({"calories", "protein"}, {"calories": None}, ("calories",), False, {"protein"}),
    (set(), {"calories": None}, ("calories",), False, set()),
]


@pytest.mark.parametrize(("current", "written", "marked", "expected"), PERSON)
def test_a_persons_write_clears_only_what_it_sets(current, written, marked, expected):
    assert marks_after(current, written, marked, by_person=True) == expected


@pytest.mark.parametrize(("current", "written", "marked", "expected"), AGENT)
def test_an_agents_write_never_clears_a_mark(current, written, marked, expected):
    assert marks_after(current, written, marked, by_person=False) == expected


@pytest.mark.parametrize(
    ("current", "written", "marked", "by_person", "expected"), ABSENT
)
def test_an_absent_value_loses_its_mark(current, written, marked, by_person, expected):
    assert marks_after(current, written, marked, by_person=by_person) == expected
