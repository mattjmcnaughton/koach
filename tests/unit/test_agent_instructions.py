"""The built-in agent's instructions (TDD 8, D20)."""

from datetime import date
from types import SimpleNamespace

import pytest

from koach.agents.instructions import KoachDeps, instructions


@pytest.mark.parametrize("mode", ["read_only", "apply_directly"])
def test_earlier_writes_are_not_judged_by_the_current_mode(mode):
    # Told only the current mode, the agent called writes it had saved under
    # Apply directly breaches of a later Read only.
    deps = KoachDeps(agent_mode=mode, today=date(2026, 11, 29), time_zone="UTC")
    text = instructions(SimpleNamespace(deps=deps))  # ty: ignore[invalid-argument-type]
    assert "The agent mode can change between Turns" in text
    assert "allowed by the mode at the time" in text
