"""Run assembled season-training acceptance verification."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from tests.e2e import run_history

ROOT = Path(__file__).parents[2]
SNAPSHOT_SELECTOR = (
    "tests/integration/test_schedule_api.py::"
    "test_template_and_direct_schedule_round_trip_and_snapshot"
)
ACCOUNT_ZONE_SELECTOR = (
    "tests/integration/test_schedule_api.py::"
    "test_today_uses_account_zone_and_keeps_previous_season_commitment"
)
OUTCOMES_SELECTOR = (
    "tests/integration/test_recording_api.py::"
    "test_all_outcomes_preserve_plan_and_persist_only_explicit_actuals"
)
MIDNIGHT_SELECTOR = (
    "tests/integration/test_schedule_conflicts_api.py::"
    "test_both_midnight_directions_exact_week_and_clock_advance_stay_unrecorded"
)
FOCUSED_TESTS = (
    "tests/integration/test_restart_persistence.py",
    "tests/integration/test_auth_api.py::test_cookie_authenticated_mutations_require_exact_same_origin",
    "tests/integration/test_auth_api.py::test_csrf_guard_preserves_safe_reads_and_anonymous_api_401",
    "tests/integration/test_auth_api.py::test_authenticated_logout_requires_same_origin",
    SNAPSHOT_SELECTOR,
    ACCOUNT_ZONE_SELECTOR,
    OUTCOMES_SELECTOR,
    MIDNIGHT_SELECTOR,
    "tests/unit/test_personal_route_inventory.py",
)
ACCEPTANCE_COVERAGE = {
    "AC-01": "seasons browser journey and restart persistence",
    "AC-02": "seasons and History browser journeys",
    "AC-03": (f"templates and schedule browser journeys plus {SNAPSHOT_SELECTOR}"),
    "AC-04": (
        f"schedule browser journey plus {ACCOUNT_ZONE_SELECTOR} and {MIDNIGHT_SELECTOR}"
    ),
    "AC-05": (f"quick recording and History browser journeys plus {OUTCOMES_SELECTOR}"),
    "AC-06": "detailed recording and History browser journeys",
    "AC-07": (f"recording browser journey plus {OUTCOMES_SELECTOR}"),
    "AC-08": (f"recording browser journey plus {OUTCOMES_SELECTOR}"),
    "AC-09": "detailed recording browser journey",
    "AC-10": (
        f"schedule and History journeys plus {ACCOUNT_ZONE_SELECTOR} and "
        f"{MIDNIGHT_SELECTOR}"
    ),
    "AC-11": "recording, detailed recording, and correction browser journeys",
    "AC-12": "real Keycloak browser journey, route inventory, CSRF, and restart",
}


def main() -> None:
    subprocess.run(
        [sys.executable, "-m", "pytest", *FOCUSED_TESTS],
        cwd=ROOT,
        env={**os.environ, "TZ": "America/Los_Angeles"},
        check=True,
    )
    run_history.main()
    for criterion, evidence in ACCEPTANCE_COVERAGE.items():
        print(f"{criterion}: {evidence}")


if __name__ == "__main__":
    main()
