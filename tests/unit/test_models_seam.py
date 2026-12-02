"""The model seam (T05, ADR 0003, constitution 4.4)."""

import json
import pkgutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
import yaml
from cryptography.fernet import Fernet
from pydantic import SecretStr, ValidationError
from pydantic_ai import Agent
from pydantic_ai.messages import (
    ModelRequest,
    ModelResponse,
    TextPart,
    ToolCallPart,
    UserPromptPart,
)
from pydantic_ai.models.function import FunctionModel

import koach
from koach.config import MODEL_ALLOWLIST, Settings
from koach.services.models_stub import (
    FORCE_FAILURE,
    STUB_CALLS,
    STUB_REPLY,
    StubModelError,
    scripted_model,
    stub_model,
)

REPO = Path(__file__).resolve().parents[2]

# --- configuration -----------------------------------------------------------


@pytest.fixture(autouse=True)
def _no_model_environment(monkeypatch):
    # Settings read the environment; a real key there must not change results.
    for name in ("ENVIRONMENT", "OPENROUTER_API_KEY", "MODEL_BUILT_IN_AGENT"):
        monkeypatch.delenv(name, raising=False)


# Production also refuses a database URL without ssl=verify-full.
_DATABASE_URL = "postgresql+asyncpg://u:p@db.example.test/koach?ssl=verify-full"


def _settings(**values: Any) -> Settings:
    values.setdefault("database_url", _DATABASE_URL)
    # Production also refuses development sign-in values (T04).
    values: dict[str, Any] = {
        "public_origin": "https://koach.example.test",
        "oidc_issuer": "https://id.example.test/",
        "oidc_client_id": "synthetic-client",
        "oidc_client_secret": "synthetic-secret",
        "sign_up_allowlist": "ada@example.test",
        "model_key_encryption_key": Fernet.generate_key().decode(),
        **values,
    }
    return Settings(_env_file=None, **values)


def test_production_refuses_the_stub():
    with pytest.raises(ValidationError, match="MODEL_BUILT_IN_AGENT is the stub"):
        _settings(
            environment="production",
            model_built_in_agent="stub",
        )


@pytest.mark.parametrize("environment", ["development", "test", "production"])
def test_a_role_outside_the_allowlist_is_refused(environment):
    with pytest.raises(ValidationError, match="not on the allowlist"):
        _settings(
            environment=environment,
            model_built_in_agent="openai/gpt-4o",
        )


def test_an_unknown_environment_is_refused():
    with pytest.raises(ValidationError):
        _settings(environment="prod")


def test_production_accepts_an_allowlisted_model_with_a_key():
    model = sorted(MODEL_ALLOWLIST)[0]
    settings = _settings(environment="production", model_built_in_agent=model)
    assert settings.model_built_in_agent == model


def test_development_defaults_to_the_stub():
    assert _settings().model_built_in_agent == "stub"


def test_tests_may_use_the_stub():
    assert (
        _settings(environment="test", model_built_in_agent="stub").environment == "test"
    )


def test_the_box_runs_in_production_with_an_allowlisted_model():
    # The deployed environment must reach the refusals, not skip them.
    box = yaml.safe_load((REPO / ".amp" / "box.yaml").read_text())
    env = box["services"]["web"]["env"]
    assert env["ENVIRONMENT"] == "production"
    assert env["MODEL_BUILT_IN_AGENT"] in MODEL_ALLOWLIST


def test_the_stub_needs_no_key(monkeypatch):
    from koach.services import models

    monkeypatch.setattr(models, "settings", _settings(model_built_in_agent="stub"))
    assert models.resolve_model("built_in_agent", None) is stub_model()


@pytest.fixture
def real_model(monkeypatch):
    from koach.services import models

    monkeypatch.setattr(
        models, "settings", _settings(model_built_in_agent="openai/gpt-6-luna")
    )
    monkeypatch.setattr(models, "_cache", {})
    return models


@pytest.mark.parametrize("key", [None, SecretStr("")])
def test_a_real_model_needs_the_users_key(real_model, monkeypatch, key):
    # A key in the environment must never pay for a User without one.
    monkeypatch.setenv("OPENROUTER_API_KEY", "synthetic-operator-key")
    with pytest.raises(real_model.ModelKeyRequiredError):
        real_model.resolve_model("built_in_agent", key)


def test_each_users_key_gets_its_own_model(real_model):
    from pydantic_ai.models.openrouter import OpenRouterModel

    alice = real_model.resolve_model("built_in_agent", SecretStr("sk-or-alice"))
    assert isinstance(alice, OpenRouterModel)
    assert alice.model_name == "openai/gpt-6-luna"
    assert alice.client.api_key == "sk-or-alice"
    # The same key reuses its model, and so its connection pool.
    assert real_model.resolve_model("built_in_agent", SecretStr("sk-or-alice")) is alice
    bob = real_model.resolve_model("built_in_agent", SecretStr("sk-or-bob"))
    assert bob.client.api_key == "sk-or-bob"
    # The cache is keyed by a digest, never by the key itself.
    assert not any("sk-or-" in part for cached in real_model._cache for part in cached)


def test_every_real_model_call_asks_for_zero_data_retention(real_model, monkeypatch):
    import httpx

    sent: list[dict] = []

    def handle(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        return httpx.Response(
            200,
            request=request,
            json={
                "id": "synthetic",
                "object": "chat.completion",
                "created": 0,
                "model": "openai/gpt-6-luna",
                "provider": "synthetic",
                "choices": [
                    {
                        "index": 0,
                        "finish_reason": "stop",
                        "native_finish_reason": "stop",
                        "message": {"role": "assistant", "content": "ok"},
                    }
                ],
            },
        )

    model = real_model.resolve_model("built_in_agent", SecretStr("sk-or-alice"))
    # The request a real call would send to OpenRouter, answered here instead:
    # the model's own HTTP client, so a missed intercept fails, never leaves.
    monkeypatch.setattr(
        model.client,
        "_client",
        httpx.AsyncClient(transport=httpx.MockTransport(handle)),
    )
    assert Agent(model).run_sync("hello").output == "ok"
    assert sent[0]["provider"] == {"zdr": True, "data_collection": "deny"}


# --- imports -----------------------------------------------------------------

PROVIDER_SDKS = (
    "openai",
    "anthropic",
    "google.genai",
    "mistralai",
    "groq",
    "cohere",
    "pydantic_ai.providers.openai",
    "pydantic_ai.providers.openrouter",
    "pydantic_ai.models.openai",
    "pydantic_ai.models.openrouter",
)

_PROBE = """
import importlib, json, sys

attempted = []

class Recorder:
    def find_spec(self, name, path=None, target=None):
        attempted.append(name)
        return None

sys.meta_path.insert(0, Recorder())
importlib.import_module(sys.argv[1])
print(json.dumps(attempted))
"""


def _attempted_imports(module: str) -> list[str]:
    result = subprocess.run(
        [sys.executable, "-c", _PROBE, module],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(result.stdout)


def _matching(attempted: list[str], prefixes: tuple[str, ...]) -> list[str]:
    return sorted(
        {
            name
            for name in attempted
            for prefix in prefixes
            if name == prefix or name.startswith(prefix + ".")
        }
    )


def _koach_modules() -> list[str]:
    return [
        info.name
        for info in pkgutil.walk_packages(koach.__path__, prefix="koach.")
        if not info.name.startswith("koach.web.frontend")
    ]


@pytest.mark.parametrize(
    "module", [m for m in _koach_modules() if m != "koach.services.models"]
)
def test_only_the_model_service_imports_a_provider_sdk(module):
    assert _matching(_attempted_imports(module), PROVIDER_SDKS) == []


def test_the_model_service_does_import_the_provider_sdk():
    # Shows the check above can fail: the probe sees the seam's provider import.
    assert "openai" in _matching(
        _attempted_imports("koach.services.models"), PROVIDER_SDKS
    )


def test_the_app_starts_without_importing_pydantic_ai():
    assert _matching(_attempted_imports("koach.app"), ("pydantic_ai",)) == []


# --- the stub ----------------------------------------------------------------


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _recording_agent(model: FunctionModel) -> tuple[Agent, list[tuple[str, dict]]]:
    calls: list[tuple[str, dict]] = []
    agent = Agent(model)

    @agent.tool_plain
    def record_entry(kind: str, note: str | None = None) -> str:
        calls.append(("record_entry", {"kind": kind, "note": note}))
        return "entry-1"

    @agent.tool_plain
    def read_log(date: str) -> list[str]:
        calls.append(("read_log", {"date": date}))
        return ["lunch"]

    return agent, calls


SCRIPT = (
    ToolCallPart("read_log", {"date": "2026-11-28"}),
    [
        ToolCallPart("record_entry", {"kind": "meal", "note": "soup"}),
        ToolCallPart("record_entry", {"kind": "drink"}),
    ],
    "Recorded your soup and a drink.",
)
EXPECTED_CALLS = [
    ("read_log", {"date": "2026-11-28"}),
    ("record_entry", {"kind": "meal", "note": "soup"}),
    ("record_entry", {"kind": "drink", "note": None}),
]


def _assert_script_calls(calls: list[tuple[str, dict]]) -> None:
    # The read is its own step, so it comes first; the agent runs the two
    # calls of the next step concurrently, so they may finish in either order.
    assert calls[0] == EXPECTED_CALLS[0]
    assert sorted(calls[1:], key=repr) == sorted(EXPECTED_CALLS[1:], key=repr)


@pytest.mark.anyio
async def test_the_script_replays_tool_calls_then_text():
    agent, calls = _recording_agent(scripted_model(*SCRIPT))
    result = await agent.run("I had soup and a drink")
    _assert_script_calls(calls)
    assert result.output == "Recorded your soup and a drink."


@pytest.mark.anyio
async def test_the_script_replays_when_streamed():
    agent, calls = _recording_agent(scripted_model(*SCRIPT))
    async with agent.run_stream("I had soup and a drink") as run:
        deltas = [
            delta async for delta in run.stream_text(delta=True, debounce_by=None)
        ]
    _assert_script_calls(calls)
    assert len(deltas) > 1
    assert "".join(deltas) == "Recorded your soup and a drink."


@pytest.mark.anyio
async def test_one_script_spans_turns():
    agent, calls = _recording_agent(
        scripted_model(
            "Which day?", ToolCallPart("read_log", {"date": "2026-11-27"}), "1"
        )
    )
    first = await agent.run("What did I eat?")
    second = await agent.run("Yesterday", message_history=first.all_messages())
    assert (first.output, second.output) == ("Which day?", "1")
    assert calls == [("read_log", {"date": "2026-11-27"})]


@pytest.mark.anyio
async def test_a_used_up_script_fails():
    agent, _ = _recording_agent(scripted_model(ToolCallPart("read_log", {"date": "x"})))
    with pytest.raises(StubModelError, match="used up"):
        await agent.run("hi")


@pytest.mark.anyio
async def test_a_script_naming_an_unknown_tool_fails():
    agent, calls = _recording_agent(scripted_model(ToolCallPart("delete_user")))
    with pytest.raises(StubModelError, match="'delete_user'"):
        await agent.run("hi")
    assert calls == []


@pytest.mark.anyio
async def test_the_stub_replies_deterministically_per_prompt():
    agent = Agent(stub_model())
    first = (await agent.run("lunch was soup")).output
    assert (await agent.run("lunch was soup")).output == first
    assert (await agent.run("lunch was salad")).output != first


@pytest.mark.anyio
async def test_the_stub_streams_its_reply():
    agent = Agent(stub_model())
    expected = (await agent.run("lunch")).output
    async with agent.run_stream("lunch") as run:
        assert await run.get_output() == expected


@pytest.mark.anyio
async def test_the_stub_fails_on_the_sentinel_in_this_turn_only():
    agent = Agent(stub_model())
    with pytest.raises(StubModelError, match="forced"):
        await agent.run(f"lunch {FORCE_FAILURE}")

    # The sentinel in an earlier Turn's history does not fire again.
    history = [
        ModelRequest(parts=[UserPromptPart(f"hello {FORCE_FAILURE}")]),
        ModelResponse(parts=[TextPart("Hello.")]),
    ]
    assert (await agent.run("lunch", message_history=history)).output


@pytest.mark.anyio
async def test_the_stub_makes_the_calls_a_prompt_names_then_replies():
    agent = Agent(stub_model())
    seen: list[str] = []

    @agent.tool_plain
    def plan_rest(local_date: str) -> str:
        seen.append(local_date)
        return "ok"

    calls = '[{"tool": "plan_rest", "args": {"local_date": "2026-12-01"}}]'
    result = await agent.run(f"rest tomorrow {STUB_CALLS} {calls}")
    assert seen == ["2026-12-01"]
    assert result.output.startswith("Stub reply ")


@pytest.mark.anyio
async def test_the_stub_makes_each_list_in_turn_naming_what_earlier_calls_created():
    agent = Agent(stub_model())
    seen: list[tuple[str, str]] = []

    @agent.tool_plain
    def create_template(name: str) -> dict:
        seen.append(("create_template", name))
        return {"created_id": f"id-{name}"}

    @agent.tool_plain
    def plan_workout(template_id: str) -> dict:
        seen.append(("plan_workout", template_id))
        return {"created_id": "plan-1"}

    first = '[{"tool": "create_template", "args": {"name": "Upper"}}]'
    second = '[{"tool": "plan_workout", "args": {"template_id": "$created.0"}}]'
    result = await agent.run(
        f"plan upper {STUB_CALLS} {first} {STUB_CALLS} {second} {STUB_REPLY} Planned."
    )
    assert seen == [("create_template", "Upper"), ("plan_workout", "id-Upper")]
    assert result.output == "Planned."


@pytest.mark.anyio
async def test_a_sent_line_does_not_change_the_stub_reply():
    # History starts each person's message with when it was sent (T82); the
    # stub's reply must not change with that clock.
    agent = Agent(stub_model())
    plain = (await agent.run("I did legs yesterday")).output
    for sent in (
        "Monday 30 November 2026, 11:30 pm",
        "Friday 4 December 2026, 6:02 am",
    ):
        stamped = await agent.run(f"[Sent {sent}]\nI did legs yesterday")
        assert stamped.output == plain
