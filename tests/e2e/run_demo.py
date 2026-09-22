"""Run the real-browser season-training demo recorder in an isolated database."""

from __future__ import annotations

import os

from tests.e2e.browser_runner import run_isolated_project


def main() -> None:
    output_dir = os.environ.get(
        "KOACH_DEMO_OUTPUT_DIR", "/tmp/koach-season-training-demo-rehearsal"
    )
    run_isolated_project(
        "demo",
        ("tests/e2e/demo.spec.ts",),
        project="demo",
        config="playwright.demo.config.ts",
        extra_env={
            "KOACH_DEMO_OUTPUT_DIR": output_dir,
            "KOACH_SCREENSHOT_DIR": output_dir,
            "KOACH_DEMO_PAUSE_MS": os.environ.get("KOACH_DEMO_PAUSE_MS", "11000"),
        },
    )


if __name__ == "__main__":
    main()
