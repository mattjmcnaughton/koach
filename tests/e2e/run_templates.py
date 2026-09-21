"""Run each template browser project against its own disposable database."""

from __future__ import annotations

from tests.e2e.browser_runner import run_isolated_projects

SPECS = (
    "tests/e2e/templates.spec.ts",
    "tests/e2e/seasons.spec.ts",
    "tests/e2e/auth.spec.ts",
)


def main() -> None:
    run_isolated_projects("templates", SPECS)


if __name__ == "__main__":
    main()
