"""Which progression rule fits each exercise of a session (T50, TDD R2 5.6).

Every row of 5.6's table, with the expected fits written by hand, and how a
template save moves rules to its new rows. Synthetic data only.
"""

from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest

from koach.domain.progression_rules import Fit, Rule, Session, fitting, moves

BENCH, ROW, RIDE = uuid4(), uuid4(), uuid4()
UPPER_A, UPPER_B = uuid4(), uuid4()
LIFT_TWICE, OTHER_SYSTEM = uuid4(), uuid4()
NOW = datetime(2026, 11, 29, tzinfo=UTC)


def _rule(text: str, **scope) -> Rule:
    return Rule(id=uuid4(), text=text, created_at=NOW, **scope)


def _on_template(text: str, template_id: UUID, exercise_id: UUID) -> Rule:
    return _rule(
        text,
        workout_exercise_id=uuid4(),
        template_id=template_id,
        exercise_id=exercise_id,
    )


BENCH_IN_UPPER_A = _on_template("add 2.5 kg when all sets hit 5", UPPER_A, BENCH)
SYSTEM = _rule("add 5 lb a week", system_id=LIFT_TWICE)
STRENGTH = _rule("add 5 lb", activity_type="strength")

FULFILS_UPPER_A = Session("strength", [BENCH, ROW], UPPER_A, LIFT_TWICE)


def _fits(session: Session, rules: list[Rule]) -> dict[UUID, Rule | None]:
    return {fit.exercise_id: fit.rule for fit in fitting(session, rules)}


@pytest.mark.parametrize(
    ("session", "rules", "expected"),
    [
        pytest.param(
            FULFILS_UPPER_A,
            [STRENGTH, SYSTEM, BENCH_IN_UPPER_A],
            {BENCH: BENCH_IN_UPPER_A, ROW: SYSTEM},
            id="bench: the template's; row: the system's",
        ),
        pytest.param(
            FULFILS_UPPER_A,
            [STRENGTH, BENCH_IN_UPPER_A],
            {BENCH: BENCH_IN_UPPER_A, ROW: STRENGTH},
            id="no system rule: bench the template's; row strength's",
        ),
        pytest.param(
            Session("strength", [BENCH, ROW]),
            [STRENGTH, SYSTEM, BENCH_IN_UPPER_A],
            {BENCH: STRENGTH, ROW: STRENGTH},
            id="no planned workout fulfilled: every exercise strength's",
        ),
        pytest.param(
            Session("ride", [RIDE]),
            [STRENGTH],
            {RIDE: None},
            id="a ride with a strength rule only: none",
        ),
    ],
)
def test_each_exercise_gets_the_most_specific_rule_that_fits(session, rules, expected):
    assert _fits(session, rules) == expected


def test_rules_on_another_template_or_system_do_not_fit():
    elsewhere = Session("strength", [BENCH, ROW], UPPER_B, OTHER_SYSTEM)
    assert _fits(elsewhere, [BENCH_IN_UPPER_A, SYSTEM]) == {BENCH: None, ROW: None}


def test_the_rule_names_the_scope_it_came_from_in_session_order():
    found = fitting(FULFILS_UPPER_A, [SYSTEM, BENCH_IN_UPPER_A])
    assert found == [Fit(BENCH, BENCH_IN_UPPER_A), Fit(ROW, SYSTEM)]
    assert [f.rule.kind for f in found if f.rule] == ["template_exercise", "system"]


def test_an_exercise_twice_in_the_template_takes_the_first_rule_given():
    second = _on_template("hold the load", UPPER_A, BENCH)
    assert _fits(FULFILS_UPPER_A, [BENCH_IN_UPPER_A, second])[BENCH] == (
        BENCH_IN_UPPER_A
    )


def test_a_row_moves_to_the_same_occurrence_of_its_exercise():
    a1, b1, a2, a3 = uuid4(), uuid4(), uuid4(), uuid4()
    n_b, n_a1, n_a2 = uuid4(), uuid4(), uuid4()
    # Old: bench, row, bench, bench. New: row, bench, bench.
    old = [(a1, BENCH), (b1, ROW), (a2, BENCH), (a3, BENCH)]
    new = [(n_b, ROW), (n_a1, BENCH), (n_a2, BENCH)]
    # The first bench to the first, the second to the second; the third is gone.
    assert moves(old, new) == {a1: n_a1, b1: n_b, a2: n_a2, a3: None}


def test_an_exercise_the_new_list_drops_moves_nowhere():
    a1 = uuid4()
    assert moves([(a1, BENCH)], [(uuid4(), ROW)]) == {a1: None}
    assert moves([], [(uuid4(), ROW)]) == {}
