"""Run the real-browser season-training demo recorder in an isolated database."""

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


def main() -> None:
    if "BASE_URL" in os.environ:
        raise SystemExit("BASE_URL must be unset; the demo requires its managed server")
    database_url = make_url(settings.database_url).set(
        database=f"koach_e2e_demo_{uuid.uuid4().hex}"
    )
    asyncio.run(create_database(database_url))
    output_dir = os.environ.get(
        "KOACH_DEMO_OUTPUT_DIR", "/tmp/koach-season-training-demo-rehearsal"
    )
    try:
        subprocess.run(
            [
                "pnpm",
                "exec",
                "playwright",
                "test",
                "tests/e2e/demo.spec.ts",
                "--project=demo",
                "--config=playwright.demo.config.ts",
            ],
            cwd=FRONTEND,
            env={
                **os.environ,
                "DATABASE_URL": render_url(database_url),
                "TZ": "America/Los_Angeles",
                "KOACH_DEMO_OUTPUT_DIR": output_dir,
                "KOACH_SCREENSHOT_DIR": output_dir,
                "KOACH_DEMO_PAUSE_MS": os.environ.get("KOACH_DEMO_PAUSE_MS", "11000"),
            },
            check=True,
        )
    finally:
        asyncio.run(drop_database(database_url))


if __name__ == "__main__":
    main()
