"""Run W7 recording and retained browser journeys with isolated databases."""

from __future__ import annotations

from tests.e2e import recording_suites


def main() -> None:
    recording_suites.run_retained_recording_suites("w7")


if __name__ == "__main__":
    main()
