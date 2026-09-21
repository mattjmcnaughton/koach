"""Run W7 recording and retained browser journeys with isolated databases."""

from __future__ import annotations

from tests.e2e.browser_runner import run_isolated_projects

REGRESSION_SPECS = (
    "tests/e2e/auth.spec.ts",
    "tests/e2e/seasons.spec.ts",
    "tests/e2e/templates.spec.ts",
)
SCHEDULE_SPECS = ("tests/e2e/schedule.spec.ts",)
RECORDING_SPECS = ("tests/e2e/recording.spec.ts",)


def main() -> None:
    run_isolated_projects("w7reg", REGRESSION_SPECS)
    run_isolated_projects("w7sched", SCHEDULE_SPECS)
    run_isolated_projects("w7", RECORDING_SPECS)


if __name__ == "__main__":
    main()
