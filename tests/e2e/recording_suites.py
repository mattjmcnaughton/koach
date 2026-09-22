"""Shared retained browser suites for recording feature runners."""

from __future__ import annotations

from tests.e2e.browser_runner import run_isolated_projects

RETAINED_RECORDING_SUITES = (
    (
        "reg",
        (
            "tests/e2e/auth.spec.ts",
            "tests/e2e/seasons.spec.ts",
            "tests/e2e/templates.spec.ts",
        ),
    ),
    ("sched", ("tests/e2e/schedule.spec.ts",)),
    ("quick", ("tests/e2e/recording.spec.ts",)),
)


def run_retained_recording_suites(prefix: str) -> None:
    for suffix, specs in RETAINED_RECORDING_SUITES:
        run_isolated_projects(f"{prefix}_{suffix}", specs)
