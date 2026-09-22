"""Run W9 history corrections and every retained browser journey."""

from __future__ import annotations

from tests.e2e import recording_suites
from tests.e2e.browser_runner import run_isolated_projects

DETAILED_SPECS = ("tests/e2e/detailed-recording.spec.ts",)
HISTORY_SPECS = ("tests/e2e/history-corrections.spec.ts",)


def main() -> None:
    recording_suites.run_retained_recording_suites("w9")
    run_isolated_projects("w9_detail", DETAILED_SPECS)
    run_isolated_projects("w9_history", HISTORY_SPECS)


if __name__ == "__main__":
    main()
