"""Managed Playwright projects with isolated disposable databases."""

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


def run_isolated_projects(feature: str, specs: tuple[str, ...]) -> None:
    if "BASE_URL" in os.environ:
        raise SystemExit(
            f"BASE_URL must be unset; {feature} browser tests require "
            "the managed local server"
        )
    base_url = make_url(settings.database_url)
    for project in ("desktop", "mobile"):
        database_url = base_url.set(
            database=f"koach_e2e_{feature}_{project}_{uuid.uuid4().hex}"
        )
        asyncio.run(create_database(database_url))
        try:
            subprocess.run(
                [
                    "pnpm",
                    "exec",
                    "playwright",
                    "test",
                    *specs,
                    f"--project={project}",
                ],
                cwd=FRONTEND,
                env={
                    **os.environ,
                    "DATABASE_URL": render_url(database_url),
                    "TZ": "America/Los_Angeles",
                },
                check=True,
            )
        finally:
            asyncio.run(drop_database(database_url))
