"""The built-in agent's instructions (TDD 8, D20)."""

from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from koach.agents.instructions import KoachDeps, instructions


@pytest.mark.parametrize("mode", ["read_only", "apply_directly"])
def test_earlier_writes_are_not_judged_by_the_current_mode(mode):
    # Told only the current mode, the agent called writes it had saved under
    # Apply directly breaches of a later Read only.
    deps = KoachDeps(
        agent_mode=mode, now=datetime(2026, 11, 29, tzinfo=UTC), time_zone="UTC"
    )
    text = instructions(SimpleNamespace(deps=deps))  # ty: ignore[invalid-argument-type]
    assert "The agent mode can change between Turns" in text
    assert "allowed by the mode at the time" in text


def test_both_agents_read_now_as_a_weekday_and_a_week_in_the_zone():
    # 02:14 UTC on Thu 3 Dec is Wednesday evening in New York (T82).
    from koach.agents import suggestions

    now = datetime(2026, 12, 3, 2, 14, tzinfo=UTC)
    zone = "America/New_York"
    koach_text = instructions(
        SimpleNamespace(  # ty: ignore[invalid-argument-type]
            deps=KoachDeps(agent_mode="apply_directly", now=now, time_zone=zone)
        )
    )
    suggestion_text = suggestions.instructions(
        SimpleNamespace(  # ty: ignore[invalid-argument-type]
            deps=suggestions.SuggestionDeps(now=now, time_zone=zone)
        )
    )
    for text in (koach_text, suggestion_text):
        assert "Today is Wednesday 2 December 2026, 9:14 pm" in text
        assert "This week is Mon 30 Nov – Sun 6 Dec" in text
