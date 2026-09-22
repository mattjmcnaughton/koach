"""Run W8 detailed recording and all retained browser journeys."""

from __future__ import annotations

from tests.e2e import recording_suites
from tests.e2e.browser_runner import run_isolated_projects

DETAILED_SPECS = ("tests/e2e/detailed-recording.spec.ts",)


def main() -> None:
    recording_suites.run_retained_recording_suites("w8")
    run_isolated_projects("w8_detail", DETAILED_SPECS)


if __name__ == "__main__":
    main()
