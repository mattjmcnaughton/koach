"""Run W8 detailed recording and all retained browser journeys."""

from __future__ import annotations

from tests.e2e.browser_runner import run_isolated_projects

REGRESSION_SPECS = (
    "tests/e2e/auth.spec.ts",
    "tests/e2e/seasons.spec.ts",
    "tests/e2e/templates.spec.ts",
)
SCHEDULE_SPECS = ("tests/e2e/schedule.spec.ts",)
RECORDING_SPECS = ("tests/e2e/recording.spec.ts",)
DETAILED_SPECS = ("tests/e2e/detailed-recording.spec.ts",)


def main() -> None:
    run_isolated_projects("w8reg", REGRESSION_SPECS)
    run_isolated_projects("w8sched", SCHEDULE_SPECS)
    run_isolated_projects("w8quick", RECORDING_SPECS)
    run_isolated_projects("w8", DETAILED_SPECS)


if __name__ == "__main__":
    main()
