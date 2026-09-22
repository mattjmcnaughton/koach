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


def run_isolated_project(
    label: str,
    specs: tuple[str, ...],
    *,
    project: str,
    config: str | None = None,
    extra_env: dict[str, str] | None = None,
) -> None:
    if "BASE_URL" in os.environ:
        raise SystemExit(
            f"BASE_URL must be unset; {label} browser tests require "
            "the managed local server"
        )
    base_url = make_url(settings.database_url)
    database_url = base_url.set(database=f"koach_e2e_{label}_{uuid.uuid4().hex}")
    command = [
        "pnpm",
        "exec",
        "playwright",
        "test",
        *specs,
        f"--project={project}",
    ]
    if config is not None:
        command.append(f"--config={config}")
    asyncio.run(create_database(database_url))
    try:
        subprocess.run(
            command,
            cwd=FRONTEND,
            env={
                **os.environ,
                "DATABASE_URL": render_url(database_url),
                "TZ": "America/Los_Angeles",
                **(extra_env or {}),
            },
            check=True,
        )
    finally:
        asyncio.run(drop_database(database_url))


def run_isolated_projects(feature: str, specs: tuple[str, ...]) -> None:
    for project in ("desktop", "mobile"):
        run_isolated_project(
            f"{feature}_{project}",
            specs,
            project=project,
        )
