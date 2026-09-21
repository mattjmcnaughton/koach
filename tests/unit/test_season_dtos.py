from datetime import date

import pytest
from pydantic import ValidationError

from koach.dtos.seasons import GoalCreate, GoalUpdate, SeasonCreate, SeasonUpdate


def test_season_text_is_trimmed_and_valid_unicode_round_trips() -> None:
    season = SeasonCreate(name="  2026 Q3 ", starts_on=date(2026, 7, 1))
    goal = GoalCreate(
        description="  Start cycling ",
        strategy="  Ride to cafés on weekends ",
    )

    assert season.name == "2026 Q3"
    assert goal.description == "Start cycling"
    assert goal.strategy == "Ride to cafés on weekends"


@pytest.mark.parametrize("value", ["", " \t\n", "\u2003\u3000"])
def test_required_text_rejects_blank_unicode_whitespace(value: str) -> None:
    with pytest.raises(ValidationError):
        SeasonCreate(name=value, starts_on=date(2026, 7, 1))
    with pytest.raises(ValidationError):
        GoalCreate(description=value)


def test_optional_strategy_normalizes_blank_to_none() -> None:
    assert (
        GoalCreate(description="Cut out alcohol", strategy=" \u2003 ").strategy is None
    )
    assert GoalUpdate(strategy="\n").strategy is None


def test_text_bounds_and_date_ranges_are_enforced() -> None:
    with pytest.raises(ValidationError):
        SeasonCreate(name="x" * 121, starts_on=date(2026, 7, 1))
    with pytest.raises(ValidationError):
        GoalCreate(description="x" * 501)
    with pytest.raises(ValidationError):
        GoalCreate(description="valid", strategy="x" * 2001)
    with pytest.raises(ValidationError, match="end date"):
        SeasonCreate(
            name="backwards",
            starts_on=date(2026, 9, 1),
            ends_on=date(2026, 8, 31),
        )
    with pytest.raises(ValidationError, match="end date"):
        SeasonUpdate(
            name="backwards",
            starts_on=date(2026, 9, 1),
            ends_on=date(2026, 8, 31),
        )
