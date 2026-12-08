"""The built-in agent offers a first program, and a week cleared (T48, PROP-1, AGT-14).

Its start leaves out `slots`: drafting fills them from the preview (T61, D39).

Koach runs on a stub model whose replies are scripted. Each step reads the
replies to the calls before it, as a model does, so a later write can name
what an earlier write in the same offer creates. All data is synthetic. The
program starts on the Monday a week after next, so its lines read a date,
never "tomorrow". Expected lines and counts are written by hand.
"""

from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from pydantic_ai.messages import (
    ModelMessage,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
)

from koach.domain.dates import local_date
from koach.services import conversation, seasons
from koach.services.models_stub import _function_model
from tests.integration import test_agent_instructions, test_auth
from tests.integration.test_agent_instructions import person
from tests.integration.test_training import _library

_scalar = test_auth._scalar
_sign_in_settings = test_auth._sign_in_settings
app = test_auth.app
browsers = test_auth.browsers
sessions = test_auth.sessions
_no_reply_left_running = test_agent_instructions._no_reply_left_running

pytestmark = pytest.mark.anyio

# Sunday 22:30 in New York, already Monday in UTC: the day boundary these tests
# once failed on. Koach's today (`seasons.now`) and the tests' agree.
PINNED = datetime(2026, 12, 7, 3, 30, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _pinned_clock(monkeypatch):
    monkeypatch.setattr(seasons, "now", lambda: PINNED)


# What the person's app holds outside the record of Turns, calls and offers.
WRITTEN = (
    "SELECT count(*) FROM audit_log WHERE table_name NOT IN"
    " ('tool_calls', 'turns', 'conversations', 'offers',"
    " 'offer_writes')"
)

Step = Callable[[list[dict[str, Any]]], list[ToolCallPart] | str]


def _replies(messages: list[ModelMessage]) -> list[dict[str, Any]]:
    """Every tool reply this Turn's model has seen, in order."""
    return [
        part.model_response_object()
        for message in messages
        for part in getattr(message, "parts", [])
        if isinstance(part, ToolReturnPart)
    ]


async def _turn(sessions, monkeypatch, user_id: UUID, said: str, *steps: Step):
    remaining = list(steps)

    def respond(messages, info) -> ModelResponse:
        step = remaining.pop(0)(_replies(messages))
        if isinstance(step, str):
            return ModelResponse(parts=[TextPart(step)])
        return ModelResponse(parts=step)

    model = _function_model(respond, "stub-program")
    monkeypatch.setattr(conversation, "_resolve", lambda key: model)
    started = await conversation.start_reply(sessions, person(user_id), uuid4(), said)
    assert isinstance(started, conversation.StartedReply)
    assert started.reply.task is not None
    await started.reply.task
    assert started.reply.events[-1]["type"] == "done", started.reply.events
    assert remaining == []


def _offer(writes: list[tuple[str, dict]], title: str | None = None) -> ToolCallPart:
    body: dict[str, Any] = {"writes": [{"tool": t, "arguments": a} for t, a in writes]}
    if title:
        body["title"] = title
    return ToolCallPart("offer_changes", body)


def _on(day: date, today: date) -> str:
    shown = f"on {day:%a} {day.day} {day:%b}"
    return shown if day.year == today.year else f"{shown} {day.year}"


async def _open(browser) -> list[dict]:
    found = await browser.koach.get("/api/offers", params={"status": "open"})
    return found.json()["offers"]


async def test_a_four_week_program_is_one_offer_and_a_cleared_week_another(
    browsers, sessions, owner_engine, monkeypatch
):
    ada = browsers()
    await ada.sign_in("ada")
    user_id = UUID((await ada.me()).json()["user_id"])
    zone = (await ada.koach.get("/api/profile")).json()["time_zone"]
    today = local_date(PINNED, zone)
    start = today - timedelta(days=today.weekday()) + timedelta(days=14)
    library = await _library(ada)

    def five(name: str) -> dict:
        return {
            "exercise_id": library[name]["id"],
            "sets": [{"reps_min": 5, "reps_max": 5}] * 3,
        }

    def templates(_):
        return [
            _offer(
                [
                    (
                        "create_template",
                        {
                            "name": n,
                            "activity_type": "strength",
                            "exercises": [five(e)],
                        },
                    )
                    for n, e in (("Upper A", "Bench press"), ("Lower A", "Back squat"))
                ],
                title="Strength block",
            )
        ]

    def program(replies):
        upper, lower = (w["created_id"] for w in replies[-1]["writes"])
        slots = [
            {"week": week, "weekday": day, "template_id": t}
            for week in range(1, 5)
            for day, t in ((1, upper), (4, lower))
        ]
        return [
            _offer(
                [
                    (
                        "create_program",
                        {"name": "Strength block", "weeks": 4, "slots": slots},
                    )
                ]
            )
        ]

    def run(replies):
        [made] = replies[-1]["writes"]
        return [
            _offer(
                [
                    (
                        "start_program",
                        {
                            "program_id": made["created_id"],
                            "starts_on": start.isoformat(),
                        },
                    )
                ]
            )
        ]

    before = await _scalar(owner_engine, WRITTEN)
    await _turn(
        sessions,
        monkeypatch,
        user_id,
        "make me a 4-week program, twice a week",
        templates,
        program,
        run,
        lambda _: "Here's a 4-week block, twice a week.",
    )
    [offer] = await _open(ada)
    assert offer["title"] == "Strength block"
    # "2 templates · 1 program · 8 workouts", in the count's fixed order.
    assert offer["counts"] == [
        {"noun": "template", "count": 2},
        {"noun": "program", "count": 1},
        {"noun": "workout", "count": 8},
    ]
    assert [line["line"] for line in offer["lines"]] == [
        "Template \u201cUpper A\u201d, 1 exercise",
        "Template \u201cLower A\u201d, 1 exercise",
        "Program \u201cStrength block\u201d: 4 weeks, 8 workouts a run",
        f"Start \u201cStrength block\u201d {_on(start, today)}: 8 workouts",
    ]
    # Drafting changed nothing in the person's app.
    assert await _scalar(owner_engine, WRITTEN) == before

    applied = await ada.koach.post(f"/api/offers/{offer['id']}/apply")
    assert applied.json()["offer"]["status"] == "applied", applied.text
    span = {"from": start.isoformat(), "to": (start + timedelta(27)).isoformat()}
    planned = (await ada.koach.get("/api/plan-items", params=span)).json()["plan_items"]
    assert [
        (i["local_date"], i["workout"]["name"], i["workout"]["program"]["week"])
        for i in planned
    ] == [
        ((start + timedelta(7 * (w - 1) + d)).isoformat(), name, w)
        for w in range(1, 5)
        for d, name in ((0, "Upper A"), (3, "Lower A"))
    ]
    assert {i["workout"]["program"]["name"] for i in planned} == {"Strength block"}
    sunday = start + timedelta(6)

    def week(_):
        return [
            ToolCallPart(
                "list_plan_items",
                {"start": start.isoformat(), "end": sunday.isoformat()},
            )
        ]

    def clear(replies):
        return [
            _offer(
                [
                    ("remove_plan_item", {"plan_item_id": item["id"]})
                    for item in replies[-1]["plan_items"]
                ],
                title="Travel week",
            )
        ]

    await _turn(
        sessions,
        monkeypatch,
        user_id,
        "clear next week, I'm travelling",
        week,
        clear,
        lambda _: "I'd clear that week's two workouts.",
    )
    [cleared] = await _open(ada)
    assert [line["line"] for line in cleared["lines"]] == [
        f"Remove \u201cUpper A\u201d {_on(start, today)}",
        f"Remove \u201cLower A\u201d {_on(start + timedelta(3), today)}",
    ]
    assert cleared["counts"] == [{"noun": "plan item", "count": 2}]
    # Still planned until the person applies it.
    again = await ada.koach.get("/api/plan-items", params=span)
    assert len(again.json()["plan_items"]) == 8


async def test_an_offered_start_is_refused_whole_if_its_list_changed_by_apply(
    browsers, sessions, owner_engine
):
    from koach.services.agent_mode import change_agent_mode
    from koach.services.tools import call_tool
    from koach.services.unit_of_work import Actor
    from tests.integration.test_agent_instructions import agent_turn
    from tests.integration.test_offers import offers_open
    from tests.integration.test_programs import _block

    ada = browsers()
    await ada.sign_in("ada")
    user_id = UUID((await ada.me()).json()["user_id"])
    zone = (await ada.koach.get("/api/profile")).json()["time_zone"]
    today = local_date(PINNED, zone)
    # A Monday two weeks out, so the line never says "today" or "tomorrow".
    start = today - timedelta(days=today.weekday()) + timedelta(days=14)
    _, _, program = await _block(ada)
    await change_agent_mode(sessions, person(user_id), "ask_first")
    turn = await agent_turn(sessions, user_id)
    agent = Actor(user_id=user_id, source="agent", interface="agent", agent_id="koach")
    drafted = await call_tool(
        sessions,
        agent,
        turn,
        0,
        "start_program",
        {"program_id": program["id"], "starts_on": start.isoformat()},
    )
    assert drafted.reply["offered"] is True, drafted.reply
    line = drafted.reply["line"]["untrusted_text"]
    # The year shows only when it isn't this one.
    assert line.startswith(f"Start \u201cStrength block\u201d {_on(start, today)}")
    assert line.endswith(": 8 workouts")
    await offers_open(sessions, turn)
    # An off day on one of its dates (week 2's Thursday), set after drafting.
    off = await ada.koach.put(
        f"/api/off-days/{start + timedelta(days=10)}",
        json={"remove_plan_item_ids": []},
    )
    assert off.status_code == 200, off.text

    shown = (
        await ada.koach.post(f"/api/offers/{drafted.result['offer_id']}/apply")
    ).json()["offer"]
    assert (shown["status"], shown["refused_code"]) == (
        "refused",
        "changed_since_listed",
    )
    assert await _scalar(owner_engine, "SELECT count(*) FROM program_runs") == 0
    assert await _scalar(owner_engine, "SELECT count(*) FROM planned_workouts") == 0
