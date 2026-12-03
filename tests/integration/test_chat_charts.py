"""Charts in the agent's chat replies (T86, plan 4.6).

The agent asks for a chart by query through `show_chart`; the server reads the
series from the log, as /api/series does, and keeps it on the tool call's
reply, which the chat draws. Koach runs on the scripted stub model, never a
real one. The clock is Saturday 5 December, noon in New York; the squat goal
starts on Sunday 29 November. All data is synthetic.
"""

# ruff: noqa: F811

import asyncio
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from pydantic_ai.messages import ToolCallPart, ToolReturnPart
from sqlalchemy import text

from koach.services import seasons
from koach.services.models_stub import scripted_model
from tests.integration import test_auth
from tests.integration.conftest import suggestions_settled
from tests.integration.test_conversation import (  # noqa: F401  (fixtures)
    _events,
    _no_reply_left_running,
    _signed_in,
    catalog,
    gate,
    koach_model,
)
from tests.integration.test_mcp import _key, agents, served  # noqa: F401
from tests.integration.test_seasons import _goal, _season
from tests.integration.test_series import START, _ok, _series, _session, _squats
from tests.integration.test_training import _library

_scalar = test_auth._scalar
_sign_in_settings = test_auth._sign_in_settings
app = test_auth.app
browsers = test_auth.browsers
sessions = test_auth.sessions

pytestmark = pytest.mark.anyio


@pytest.fixture(autouse=True)
def _saturday(monkeypatch):
    monkeypatch.setattr(seasons, "now", lambda: datetime(2026, 12, 5, 17, tzinfo=UTC))


async def _goals(ada) -> tuple[dict[str, str], dict]:
    library = await _library(ada)
    sid = (await _season(ada))["id"]
    bodies = {
        "squat": _goal(
            sid, title="Squat 140 kg × 5", kind="reach", reads="personal_record",
            direction="at_least", threshold="140", threshold_high=None,
            exercise_id=library["Back squat"]["id"], reps=5, started_on=START,
        ),
        "ten_k": _goal(
            sid, title="10K under 50:00", kind="reach", reads="best_time",
            direction="at_most", threshold="3000", threshold_high=None,
            load_unit=None, distance_m="10000", started_on=START,
        ),
    }  # fmt: skip
    goals = {
        name: (await _ok(await ada.koach.post("/api/goals", json=body)))["goal"]["id"]
        for name, body in bodies.items()
    }
    # 12 Nov's 245 lb × 5 is before the goal started; then 100 and 105 kg.
    await _session(ada, "2026-11-12", "strength", sets=_squats(library, "111.13"))
    await _session(ada, "2026-11-30", "strength", sets=_squats(library, "100"))
    await _session(ada, "2026-12-01", "strength", sets=_squats(library, "105"))
    # A strength session starts a suggestion run; the Turn waits for it.
    await suggestions_settled()
    return goals, library


async def _no_turn_running(engine, attempts: int = 500) -> None:
    """Poll until no agent Turn is `running` in the database.

    A Turn is refused with 409 `reply_running` while another runs, so each send
    first waits for the suggestions its sessions started, as the database
    records them. Never a fixed sleep.
    """
    await suggestions_settled()
    for _ in range(attempts):
        async with engine.connect() as connection:
            running = await connection.scalar(
                text("SELECT count(*) FROM turns WHERE status = 'running'")
            )
        if not running:
            return
        await asyncio.sleep(0.01)
    raise AssertionError("timed out waiting for the running Turn to end")


async def _send(
    ada, engine, said: str, conversation_id: str | None = None
) -> list[dict]:
    await _no_turn_running(engine)
    body = {"id": str(uuid4()), "text": said}
    if conversation_id:
        body["conversation_id"] = conversation_id
    sent = await ada.koach.post("/api/conversation/turns", json=body)
    assert sent.status_code == 200, sent.text
    return _events(sent.text)


async def test_chart_my_squat_draws_the_log_since_the_goal_started_and_replays_it(
    browsers, koach_model, owner_engine
):
    ada, _ = await _signed_in(browsers)
    # The setup's strength sessions each start a suggestion. With a model they
    # run, and fail, while `_goals` waits for them; without one they wait and
    # run after the first reply, beside this test's reads of `seen`.
    koach_model(scripted_model())
    goals, library = await _goals(ada)
    squat_query = {"kind": "goal", "goal_id": goals["squat"]}
    seen = koach_model(
        scripted_model(
            ToolCallPart("show_chart", squat_query),
            "Your **squat** is up 5 kg since 30 Nov:\n\n- 100 kg\n- 105 kg",
        )
    )

    events = await _send(ada, owner_engine, "Chart my squat")
    calls = [e for e in events if e["type"] == "tool_call"]
    assert [c["tool"] for c in calls] == ["show_chart"]
    squat = await _series(ada, **squat_query)
    # The card is the log's series: from 29 Nov, without 12 Nov's 245 × 5.
    assert calls[0]["chart"] == squat
    assert [p["on"] for p in squat["points"]] == ["2026-11-30", "2026-12-01"]
    assert events[-1]["type"] == "done"
    # The model reads the same series, so its words match the chart.
    [returned] = [
        part.content
        for message in seen[-1]
        for part in getattr(message, "parts", [])
        if isinstance(part, ToolReturnPart)
    ]
    assert returned["series"] == squat

    # A newer set changes the log, but the shown chart stays as it was.
    await _session(ada, "2026-12-03", "strength", sets=_squats(library, "110"))
    await suggestions_settled()
    assert len((await _series(ada, **squat_query))["points"]) == 3
    listed = (await _ok(await ada.koach.get("/api/conversations")))["conversations"]
    [conversation_id] = [c["id"] for c in listed if c["title"] == "Chart my squat"]
    shown = await _ok(await ada.koach.get(f"/api/conversations/{conversation_id}"))
    [reply] = [t for t in shown["turns"] if t["author"] == "agent"]
    [call] = reply["tool_calls"]
    assert call["chart"] == squat
    assert call["chart"]["today"] == "2026-12-05"

    # The 10K has no run of 10 km since its start: an empty series, never 0.
    koach_model(
        scripted_model(
            ToolCallPart("show_chart", {"kind": "goal", "goal_id": goals["ten_k"]}),
            "No 10K since it started.",
        )
    )
    events = await _send(ada, owner_engine, "And my 10K?", conversation_id)
    [ten_k] = [e for e in events if e["type"] == "tool_call"]
    assert ten_k["chart"]["points"] == []
    assert ten_k["chart"]["start"] == START


async def test_every_kind_of_series_names_itself_for_its_card(browsers):
    ada, _ = await _signed_in(browsers)
    titles = {
        "Run pace over 10 km": {"kind": "run_pace", "distance_m": "10000"},
        "Run pace over 21.0975 km": {"kind": "run_pace", "distance_m": "21097.5"},
        "Body weight": {"kind": "body_weight"},
        "Protein a day": {"kind": "nutrient", "nutrient": "protein"},
        "Strength sessions a week": {"kind": "sessions", "activity_type": "strength"},
        "Sessions a week": {"kind": "sessions"},
    }
    for title, query in titles.items():
        assert (await _series(ada, **query))["title"] == title


async def test_a_refused_chart_query_draws_nothing(browsers, koach_model, owner_engine):
    ada, _ = await _signed_in(browsers)
    koach_model(
        scripted_model(
            # Values are not a query: the tool refuses them.
            ToolCallPart(
                "show_chart", {"kind": "body_weight", "points": [{"value": "90"}]}
            ),
            "I couldn't draw that.",
        )
    )
    events = await _send(ada, owner_engine, "Chart 90 kg")
    [call] = [e for e in events if e["type"] == "tool_call"]
    assert (call["status"], call["chart"]) == ("failed", None)


async def test_show_chart_over_mcp_returns_the_series(browsers, agents):
    browser, _, created = await _key(browsers)
    goals, _ = await _goals(browser)
    query = {"kind": "goal", "goal_id": goals["squat"]}
    called = await agents(created["key"]).call("show_chart", query)
    assert called["isError"] is False
    assert called["structuredContent"]["series"] == await _series(browser, **query)
