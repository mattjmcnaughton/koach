from datetime import date

import pytest
from pydantic import ValidationError

from koach.dtos.seasons import GoalCreate, GoalUpdate, SeasonWrite

PYTHON_WHITESPACE = (
    " \t\n\v\f\r\x1c\x1d\x1e\x1f\x85\xa0\u1680"
    "\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a"
    "\u2028\u2029\u202f\u205f\u3000"
)


def test_season_text_is_trimmed_and_valid_unicode_round_trips() -> None:
    season = SeasonWrite(name="  2026 été ", starts_on=date(2026, 7, 1))
    goal = GoalCreate(
        description="  Start cycling 🚲 ",
        strategy="  Ride to cafés on weekends ",
    )

    assert season.name == "2026 été"
    assert goal.description == "Start cycling 🚲"
    assert goal.strategy == "Ride to cafés on weekends"


@pytest.mark.parametrize("value", ["", " \t\n", "\u2003\u3000", PYTHON_WHITESPACE])
def test_required_text_rejects_blank_unicode_whitespace(value: str) -> None:
    with pytest.raises(ValidationError):
        SeasonWrite(name=value, starts_on=date(2026, 7, 1))
    with pytest.raises(ValidationError):
        GoalCreate(description=value)


def test_optional_strategy_normalizes_blank_to_none() -> None:
    assert (
        GoalCreate(description="Cut out alcohol", strategy=" \u2003 ").strategy is None
    )
    assert GoalUpdate(strategy="\n").strategy is None


def test_text_bounds_and_date_ranges_are_enforced() -> None:
    assert len(SeasonWrite(name="x" * 120, starts_on=date(2026, 7, 1)).name) == 120
    boundary_goal = GoalCreate(description="x" * 500, strategy="y" * 2000)
    assert len(boundary_goal.description) == 500
    assert boundary_goal.strategy is not None and len(boundary_goal.strategy) == 2000
    with pytest.raises(ValidationError):
        SeasonWrite(name="x" * 121, starts_on=date(2026, 7, 1))
    with pytest.raises(ValidationError):
        GoalCreate(description="x" * 501)
    with pytest.raises(ValidationError):
        GoalCreate(description="valid", strategy="x" * 2001)
    with pytest.raises(ValidationError, match="end date"):
        SeasonWrite(
            name="backwards",
            starts_on=date(2026, 9, 1),
            ends_on=date(2026, 8, 31),
        )
