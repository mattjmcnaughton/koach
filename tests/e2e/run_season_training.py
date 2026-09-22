"""Run assembled season-training acceptance verification."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from tests.e2e import run_history

ROOT = Path(__file__).parents[2]
FOCUSED_TESTS = (
    "tests/integration/test_restart_persistence.py",
    "tests/integration/test_auth_api.py::test_cookie_authenticated_mutations_require_exact_same_origin",
    "tests/integration/test_auth_api.py::test_csrf_guard_preserves_safe_reads_and_anonymous_api_401",
    "tests/integration/test_auth_api.py::test_authenticated_logout_requires_same_origin",
    "tests/unit/test_personal_route_inventory.py",
)
ACCEPTANCE_COVERAGE = {
    "AC-01": "seasons browser journey and restart persistence",
    "AC-02": "seasons and History browser journeys",
    "AC-03": "templates and schedule browser journeys",
    "AC-04": "schedule browser journey with non-UTC projects",
    "AC-05": "quick recording and History browser journeys",
    "AC-06": "detailed recording and History browser journeys",
    "AC-07": "quick recording and History browser journeys",
    "AC-08": "quick recording and History browser journeys",
    "AC-09": "detailed recording browser journey",
    "AC-10": "schedule, detailed recording, and History browser journeys",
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
