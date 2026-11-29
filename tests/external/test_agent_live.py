"""Koach on a real model records three synthetic sentences (T20, TDD 10).

Marked `external` and skipped unless `KOACH_LIVE_OPENROUTER_KEY` holds an
OpenRouter key; `KOACH_LIVE_MODEL` picks an allowlisted model. The key bills
whoever owns it, and calls go only to zero-data-retention endpoints, as every
User's do (ADR 0007). Run it on purpose:

    KOACH_LIVE_OPENROUTER_KEY=... uv run pytest -m external tests/external

The sentences are synthetic; the checks are loose, because a real model's
estimates vary: what kind of entry each sentence records, with the agent as
source, and that meal values the person did not state are marked estimates.
"""

import os
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from pydantic import SecretStr

from koach.config import MODEL_ALLOWLIST, settings
from koach.domain.dates import local_date
from koach.services import conversation
from koach.services.auth import ensure_user
from koach.services.entries import list_entries
from koach.services.models import resolve_model
from koach.services.openrouter import OpenRouterKeys
from koach.services.unit_of_work import Actor
from tests.integration import test_auth
from tests.integration.conftest import (  # noqa: F401  (fixtures)
    app_engine,
    database,
    migrated_template,
    owner_engine,
)

sessions = test_auth.sessions
_sign_in_settings = test_auth._sign_in_settings

pytestmark = [pytest.mark.external, pytest.mark.anyio]

KEY = os.environ.get("KOACH_LIVE_OPENROUTER_KEY", "")
MODEL = os.environ.get("KOACH_LIVE_MODEL", "anthropic/claude-haiku-5.5")
ZONE = "America/New_York"

SENTENCES = [
    ("two eggs and a slice of toast for breakfast", "meal"),
    ("walked 8,400 steps today", "steps"),
    ("I weighed 81.2 kg this morning", "body_weight"),
]


@pytest.fixture(autouse=True)
def _live_model(monkeypatch):
    if not KEY:
        pytest.skip("set KOACH_LIVE_OPENROUTER_KEY to run the live-model test")
    assert MODEL in MODEL_ALLOWLIST, MODEL
    monkeypatch.setattr(settings, "model_built_in_agent", MODEL)
    model = resolve_model("built_in_agent", SecretStr(KEY))
    monkeypatch.setattr(conversation, "_resolve", lambda key: model)


async def test_three_sentences_are_recorded(sessions):
    user_id: UUID = await ensure_user(
        sessions,
        issuer=test_auth.ISSUER,
        subject="test:live@example.test",
        email="live@example.test",
        time_zone=ZONE,
        units="metric",
        openrouter=OpenRouterKeys(),
        config=test_auth.settings,
    )
    person = Actor(user_id=user_id, source="person", interface="web")
    for said, _ in SENTENCES:
        started = await conversation.start_reply(sessions, person, uuid4(), said)
        assert isinstance(started, conversation.StartedReply)
        assert started.reply.task is not None
        await started.reply.task
        assert started.reply.events[-1]["type"] == "done", started.reply.events[-1]

    today = local_date(datetime.now(UTC), ZONE)
    recorded = await list_entries(sessions, user_id, today, today)
    kinds = sorted(
        e.measurement.kind if e.measurement else e.entry.kind for e in recorded
    )
    assert kinds == sorted(kind for _, kind in SENTENCES), kinds
    assert all(e.entry.source == "agent" for e in recorded)
    [meal] = [e for e in recorded if e.entry.kind == "meal"]
    assert meal.portions, "a meal from a sentence has portions"
    for portion in meal.portions:
        assert "calories" in portion.estimated, portion.food
