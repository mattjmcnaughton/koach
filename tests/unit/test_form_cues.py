"""Form cues: the rule for a person's own list, and Koach's cues meeting it."""

import pytest

from koach.domain.training import form_cues
from koach.seeds.exercises import SEED_EXERCISES
from koach.seeds.form_cues import FORM_CUES


def test_own_cues_are_trimmed_and_blanks_dropped_in_order():
    assert form_cues([" Brace ", "", "  ", "Drive up"]) == ["Brace", "Drive up"]
    assert form_cues([]) == []


def test_seven_cues_or_one_over_80_characters_are_refused():
    assert len(form_cues(["c"] * 6 + [" "])) == 6
    with pytest.raises(ValueError, match="at most 6"):
        form_cues(["c"] * 7)
    assert form_cues(["x" * 80]) == ["x" * 80]
    with pytest.raises(ValueError, match="80 characters"):
        form_cues(["x" * 81])


def test_every_seed_exercise_has_koachs_cues_within_the_same_rule():
    assert FORM_CUES.keys() == {seed.seed_key for seed in SEED_EXERCISES}
    for key, cues in FORM_CUES.items():
        assert 1 <= len(cues) <= 4, key
        assert form_cues(cues) == list(cues), key
