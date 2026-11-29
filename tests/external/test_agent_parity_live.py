"""Koach on a real model uses the app: three synthetic requests (T29, ADR 0008).

Marked `external` and skipped unless `KOACH_LIVE_OPENROUTER_KEY` holds an
OpenRouter key; `KOACH_LIVE_MODEL` picks an allowlisted model. The key bills
whoever owns it, and calls go only to zero-data-retention endpoints (ADR 0007).
It signs in through the local Keycloak, as the integration tests do, and seeds
the demo season with `scripts/seed_demo.py`, so the agent works in an account
that is already in use. Run it on purpose:

    KOACH_LIVE_OPENROUTER_KEY=... uv run pytest -m external \\
        tests/external/test_agent_parity_live.py

The checks are loose, since a real model's choices vary: what each request
should leave in the app, not which tools it took to get there. A model that
asks a clarifying question instead of acting fails the request it asked about.
"""

import importlib.util
import json
import os
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import pytest
from pydantic import SecretStr

from koach.config import MODEL_ALLOWLIST, settings
from koach.domain.dates import local_date
from koach.services import conversation
from koach.services.models import resolve_model
from tests.integration import test_auth
from tests.integration.conftest import (  # noqa: F401  (fixtures)
    app_engine,
    database,
    migrated_template,
    owner_engine,
)

app = test_auth.app
browsers = test_auth.browsers
sessions = test_auth.sessions
_sign_in_settings = test_auth._sign_in_settings

pytestmark = [pytest.mark.external, pytest.mark.anyio]

KEY = os.environ.get("KOACH_LIVE_OPENROUTER_KEY", "")
MODEL = os.environ.get("KOACH_LIVE_MODEL", "anthropic/claude-haiku-5.5")
ZONE = "America/New_York"

_spec = importlib.util.spec_from_file_location(
    "seed_demo", Path(__file__).resolve().parents[2] / "scripts" / "seed_demo.py"
)
assert _spec is not None and _spec.loader is not None
seed_demo = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(seed_demo)


class _Seeding:
    """The seed's `Session.call`, on a test browser's signed-in client."""

    call = seed_demo.Session.call

    def __init__(self, browser) -> None:
        self.koach = browser.koach


@pytest.fixture(autouse=True)
def _live_model(monkeypatch):
    if not KEY:
        pytest.skip("set KOACH_LIVE_OPENROUTER_KEY to run the live-model test")
    assert MODEL in MODEL_ALLOWLIST, MODEL
    monkeypatch.setattr(settings, "model_built_in_agent", MODEL)
    model = resolve_model("built_in_agent", SecretStr(KEY))
    monkeypatch.setattr(conversation, "_resolve", lambda key: model)


async def _say(browser, text: str) -> None:
    sent = await browser.koach.post(
        "/api/conversation/turns", json={"id": str(uuid4()), "text": text}
    )
    assert sent.status_code == 200, sent.text
    last = json.loads(sent.text.strip().splitlines()[-1].removeprefix("data: "))
    assert last["type"] == "done", last


def _habits(tree: dict) -> list[dict]:
    return [h for g in tree["goals"] for s in g["systems"] for h in s["habits"]]


async def test_three_requests_use_the_app(browsers, owner_engine):  # noqa: F811
    browser = browsers()
    await browser.sign_in("ada")
    today = local_date(datetime.now(UTC), ZONE)
    await seed_demo.seed_season(_Seeding(browser), today - timedelta(weeks=4), today)
    # The Monday after today, and the Wednesday of that week.
    monday = today + timedelta(days=7 - today.weekday())
    wednesday = monday + timedelta(days=2)

    await _say(
        browser,
        f"Set up a cutting season starting {monday:%A %-d %B %Y} and make it my "
        "current season, with a goal of body weight at most 80 kg by "
        "1 March 2027 and a habit of 3 strength sessions a week.",
    )
    current = (
        await browser.koach.get(
            "/api/seasons/current", params={"on": monday.isoformat()}
        )
    ).json()["current"]
    assert current is not None
    assert current["season"]["starts_on"] == monday.isoformat()
    [goal] = [
        g["goal"] for g in current["goals"] if g["goal"]["reads"] == "body_weight"
    ]
    assert goal["direction"] == "at_most"
    assert Decimal(goal["threshold"]) == 80
    assert goal["end_date"] == "2027-03-01"
    [strength] = [
        h
        for h in _habits(current)
        if h["habit"]["period"] == "week" and h["habit"]["matcher"] == "training"
    ]
    assert Decimal(strength["target"]["value"]) == 3

    await _say(
        browser,
        f"From {wednesday:%A %-d %B}, make that strength habit 4 sessions a week.",
    )
    tree = (
        await browser.koach.get(
            f"/api/seasons/{current['season']['id']}",
            params={"on": wednesday.isoformat()},
        )
    ).json()
    [habit] = [h for h in _habits(tree) if h["habit"]["id"] == strength["habit"]["id"]]
    # The week holding Wednesday is judged by the new target (TDD 7.1).
    assert Decimal(habit["target"]["value"]) == 4, habit
    assert (
        monday.isoformat()
        <= habit["target"]["effective_from"]
        <= (wednesday.isoformat())
    )

    await _say(
        browser,
        "Save a workout template called Lower A: 3 sets of 5 back squats.",
    )
    templates = (await browser.koach.get("/api/templates")).json()["templates"]
    [lower] = [t for t in templates if t["name"].lower() == "lower a"]
    assert lower["activity_type"] == "strength"
    [squat] = lower["exercises"]
    assert len(squat["sets"]) == 3
    assert {s["reps_min"] for s in squat["sets"]} | {
        s["reps_max"] for s in squat["sets"]
    } <= {5, None}

    # What the agent wrote is credited to it (constitution 1.4).
    for table, row in (("seasons", current["season"]), ("workout_templates", lower)):
        source = await test_auth._scalar(
            owner_engine,
            "SELECT source FROM audit_log WHERE table_name = :t"
            " AND operation = 'INSERT' AND after ->> 'id' = :r",
            t=table,
            r=row["id"],
        )
        assert source == "agent", (table, source)
