"""Run each template browser project against its own disposable database."""

from __future__ import annotations

import asyncio
import os
import subprocess
import uuid
from pathlib import Path

from sqlalchemy.engine import make_url

from koach.config import settings
from tests.postgres import create_database, drop_database, render_url

FRONTEND = Path(__file__).parents[2] / "src/koach/web/frontend"
SPECS = (
    "tests/e2e/templates.spec.ts",
    "tests/e2e/seasons.spec.ts",
    "tests/e2e/auth.spec.ts",
)


def main() -> None:
    if "BASE_URL" in os.environ:
        raise SystemExit(
            "BASE_URL must be unset; template browser tests require "
            "the managed local server"
        )
    base_url = make_url(settings.database_url)
    for project in ("desktop", "mobile"):
        database_url = base_url.set(
            database=f"koach_e2e_templates_{project}_{uuid.uuid4().hex}"
        )
        asyncio.run(create_database(database_url))
        try:
            subprocess.run(
                [
                    "pnpm",
                    "exec",
                    "playwright",
                    "test",
                    *SPECS,
                    f"--project={project}",
                ],
                cwd=FRONTEND,
                env={**os.environ, "DATABASE_URL": render_url(database_url)},
                check=True,
            )
        finally:
            asyncio.run(drop_database(database_url))


if __name__ == "__main__":
    main()
