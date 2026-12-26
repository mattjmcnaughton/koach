"""The conversation: Turns, tool calls and the reply stream (T19, TDD 5.7, ADR 0004).

Koach is driven by the scripted stub model (T05), never a real one. A test
catalog adds two tools next to `read_profile`: `wait_here`, a read that holds
until the test opens its gate, and `record_total`, a write into the test
migration's `test_day_totals` that stands in for T11's `record_entry`.
"""

import asyncio
import json
from collections.abc import AsyncIterator
from datetime import date
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4, uuid5

import httpx
import pytest
import uvicorn
from pydantic_ai.messages import ToolCallPart, ToolReturnPart
from pydantic_ai.models.function import FunctionModel
from sqlalchemy import text

from koach.dependencies import SIGN_IN_COOKIE
from koach.domain.dates import SENT_LINE
from koach.errors import AppError
from koach.services import conversation
from koach.services.agent_mode import change_agent_mode
from koach.services.auth import ensure_user
from koach.services.models_stub import scripted_model
from koach.services.openrouter import OpenRouterKeys
from koach.services.tools import (
    CATALOG,
    CatalogTool,
    ToolCallContext,
    ToolInput,
    ToolOutcome,
    call_tool,
)
from koach.services.unit_of_work import Actor, unit_of_work
from tests.integration import test_auth
from tests.integration.conversations import all_turns, koach_conversation

_scalar = test_auth._scalar
_sign_in_settings = test_auth._sign_in_settings
app = test_auth.app
browsers = test_auth.browsers
sessions = test_auth.sessions
ORIGIN = test_auth.ORIGIN

pytestmark = pytest.mark.anyio


# --- the test catalog ---------------------------------------------------------


class WaitIn(ToolInput):
    pass


class Waited(ToolInput):
    waited: bool


class TotalIn(ToolInput):
    day: str
    value: str
    fail_after_insert: bool = False


class Total(ToolInput):
    id: UUID


class _Gate:
    """Holds `wait_here` until opened; counts the calls that reached it."""

    def __init__(self) -> None:
        self.open = asyncio.Event()
        self.reached = 0
        self.writes = 0


@pytest.fixture
def gate() -> _Gate:
    return _Gate()


@pytest.fixture
def catalog(gate: _Gate) -> dict[str, CatalogTool]:
    async def wait_here(context: ToolCallContext, _: WaitIn) -> ToolOutcome:
        gate.reached += 1
        await gate.open.wait()
        return ToolOutcome(reply=Waited(waited=True), result={"read": "nothing"})

    async def record_total(context: ToolCallContext, body: TotalIn) -> ToolOutcome:
        gate.writes += 1
        row_id = context.derived_id()
        # A service operation opens its own unit of work; here it joins the
        # tool call's transaction.
        async with unit_of_work(context.actor, context.sessions) as session:
            await session.execute(
                text(
                    "INSERT INTO test_day_totals (id, user_id, day, value)"
                    " VALUES (:id, :u, :day, :value)"
                ),
                {
                    "id": row_id,
                    "u": context.actor.user_id,
                    "day": date.fromisoformat(body.day),
                    "value": Decimal(body.value),
                },
            )
        if body.fail_after_insert:
            raise AppError("the operation failed after writing")
        return ToolOutcome(reply=Total(id=row_id), result={"id": str(row_id)})

    return {
        **CATALOG,
        "wait_here": CatalogTool(
            "wait_here", "Waits.", "GET /api/profile", WaitIn, wait_here, False
        ),
        "record_total": CatalogTool(
            "record_total",
            "Records.",
            "PUT /api/agent-mode",
            TotalIn,
            record_total,
            True,
        ),
    }


@pytest.fixture
def koach_model(monkeypatch, catalog):
    """Set the model Koach's next replies run on, and the test catalog."""
    monkeypatch.setattr(conversation, "CATALOG", catalog)
    chosen: dict[str, Any] = {}
    monkeypatch.setattr(conversation, "_resolve", lambda key: chosen["model"])

    def use(model: FunctionModel) -> list[list[Any]]:
        seen: list[list[Any]] = []
        inner, function = model.stream_function, model.function
        assert inner is not None and function is not None

        async def recording(messages, info):
            seen.append(list(messages))
            async for part in inner(messages, info):
                yield part

        chosen["model"] = FunctionModel(function, stream_function=recording)
        return seen

    return use


@pytest.fixture(autouse=True)
async def _no_reply_left_running() -> AsyncIterator[None]:
    yield
    await conversation.shutdown_replies()
    assert conversation._running == {}


# --- helpers ------------------------------------------------------------------


async def _user(sessions, email: str = "ada@example.test") -> UUID:
    return await ensure_user(
        sessions,
        issuer=test_auth.ISSUER,
        subject=f"test:{email}",
        email=email,
        time_zone="America/New_York",
        units="us",
        openrouter=OpenRouterKeys(),
        config=test_auth.settings,
    )


async def _settled(started: conversation.StartedReply) -> None:
    """Wait for the reply's task: it ends once the reply is saved."""
    assert started.reply.task is not None
    await started.reply.task


def _agent(user_id: UUID) -> Actor:
    return Actor(user_id=user_id, source="agent", interface="agent", agent_id="koach")


def _person(user_id: UUID) -> Actor:
    return Actor(user_id=user_id, source="person", interface="web")


async def _wait_until(check, what: str, attempts: int = 500) -> None:
    """Poll `check` until it is true; never a fixed sleep."""
    for _ in range(attempts):
        if await check():
            return
        await asyncio.sleep(0.01)
    raise AssertionError(f"timed out waiting for {what}")


async def _turns(engine, user_id: UUID) -> list[dict]:
    async with engine.connect() as connection:
        rows = await connection.execute(
            text(
                "SELECT id, author, agent_id, reply_to, text, status FROM turns"
                " WHERE user_id = :u ORDER BY started_at"
            ),
            {"u": user_id},
        )
        return [dict(r._mapping) for r in rows]


async def _tool_calls(engine, user_id: UUID) -> list[dict]:
    async with engine.connect() as connection:
        rows = await connection.execute(
            text(
                "SELECT turn_id, position, tool, arguments, result, status"
                " FROM tool_calls WHERE user_id = :u ORDER BY turn_id, position"
            ),
            {"u": user_id},
        )
        return [dict(r._mapping) for r in rows]


def _events(body: str) -> list[dict]:
    return [
        json.loads(line.removeprefix("data: "))
        for line in body.splitlines()
        if line.startswith("data: ")
    ]


async def _signed_in(browsers):
    browser = browsers()
    await browser.sign_in("ada")
    return browser, UUID((await browser.me()).json()["user_id"])


# --- streaming and saving -----------------------------------------------------


async def test_a_turn_streams_its_events_and_saves_turns_and_tool_calls(
    browsers, koach_model, owner_engine
):
    ada, user_id = await _signed_in(browsers)
    koach_model(scripted_model(ToolCallPart("read_profile", {}), "You use US units."))
    turn_id = uuid4()

    sent = await ada.koach.post(
        "/api/conversation/turns", json={"id": str(turn_id), "text": "What units?"}
    )

    assert sent.status_code == 200, sent.text
    assert sent.headers["content-type"].startswith("text/event-stream")
    assert sent.headers["cache-control"] == "no-store"
    events = _events(sent.text)
    # The step shows live as it starts, then as it was saved (T81).
    assert [e["type"] for e in events][:3] == ["started", "tool_start", "tool_call"]
    assert events[1] == {"type": "tool_start", "tool": "read_profile"}
    assert events[-1]["type"] == "done"
    assert "".join(e["delta"] for e in events if e["type"] == "text") == (
        "You use US units."
    )
    agent_turn = UUID(events[0]["agent_turn_id"])
    assert events[2] == {
        "type": "tool_call",
        "position": 0,
        "tool": "read_profile",
        "status": "done",
        "entry_id": None,
        "skill_id": None,
        "offer_id": None,
        "chart": None,
        "question": None,
        "options": None,
    }

    assert await _turns(owner_engine, user_id) == [
        {
            "id": turn_id,
            "author": "person",
            "agent_id": None,
            "reply_to": None,
            "text": "What units?",
            "status": "done",
        },
        {
            "id": agent_turn,
            "author": "agent",
            "agent_id": "koach",
            "reply_to": turn_id,
            "text": "You use US units.",
            "status": "done",
        },
    ]
    # References only: what was read, never a copy of the profile.
    assert await _tool_calls(owner_engine, user_id) == [
        {
            "turn_id": agent_turn,
            "position": 0,
            "tool": "read_profile",
            "arguments": {},
            "result": {"read": "profile"},
            "status": "done",
        }
    ]
    # The person's Turn is audited as the person, the reply as Koach.
    sources = await _scalar(
        owner_engine,
        "SELECT string_agg(DISTINCT source, ',' ORDER BY source)"
        " FROM audit_log WHERE table_name IN ('turns', 'tool_calls')",
    )
    assert sources == "agent,person"

    [listed] = (await ada.koach.get("/api/conversations")).json()["conversations"]
    # Titled from the first message, and started by the person (T81).
    assert (listed["title"], listed["started_by"]) == ("What units?", "person")
    read = (await ada.koach.get(f"/api/conversations/{listed['id']}")).json()
    assert read["agent_mode"] == "apply_directly"
    assert [(t["author"], t["status"]) for t in read["turns"]] == [
        ("person", "done"),
        ("agent", "done"),
    ]
    assert read["turns"][1]["tool_calls"] == [
        {
            "position": 0,
            "tool": "read_profile",
            "status": "done",
            "entry_id": None,
            "skill_id": None,
            "question": None,
            "options": None,
            "offer_id": None,
            "chart": None,
        }
    ]
    assert read["turns"][1]["offer"] is None


async def test_a_second_turn_while_a_reply_runs_is_409_before_the_stream(
    sessions, koach_model, gate, owner_engine
):
    user_id = await _user(sessions)
    koach_model(scripted_model(ToolCallPart("wait_here", {}), "Done."))
    first = await conversation.start_reply(sessions, _person(user_id), uuid4(), "First")
    assert isinstance(first, conversation.StartedReply)

    async def reached() -> bool:
        return gate.reached == 1

    await _wait_until(reached, "the reply to reach its tool")
    second = uuid4()
    with pytest.raises(conversation.ReplyRunningError):
        await conversation.start_reply(sessions, _person(user_id), second, "Second")
    # Resending the running Turn is refused the same way.
    with pytest.raises(conversation.ReplyRunningError):
        await conversation.start_reply(
            sessions, _person(user_id), first.person_turn_id, "First"
        )
    # The refusal rolled back: the second person's Turn was not saved either.
    assert [t["text"] for t in await _turns(owner_engine, user_id)] == ["First", None]

    gate.open.set()
    await _settled(first)
    assert [t["status"] for t in await _turns(owner_engine, user_id)] == [
        "done",
        "done",
    ]


async def test_the_http_conflict_comes_back_as_an_error_not_a_stream(
    browsers, koach_model, gate
):
    ada, _ = await _signed_in(browsers)
    koach_model(scripted_model(ToolCallPart("wait_here", {}), "Done."))
    running = asyncio.create_task(
        ada.koach.post(
            "/api/conversation/turns", json={"id": str(uuid4()), "text": "First"}
        )
    )

    async def reached() -> bool:
        return gate.reached == 1

    await _wait_until(reached, "the first reply to start")
    refused = await ada.koach.post(
        "/api/conversation/turns", json={"id": str(uuid4()), "text": "Second"}
    )
    assert refused.status_code == 409
    assert refused.headers["content-type"] == "application/json"
    assert refused.json()["error"]["code"] == "reply_running"
    gate.open.set()
    assert (await running).status_code == 200


async def test_resending_a_done_turn_returns_it_without_running_koach(
    browsers, koach_model, owner_engine
):
    ada, user_id = await _signed_in(browsers)
    # One request's worth of script: a second run would use it up and fail.
    seen = koach_model(scripted_model("Hello."))
    body = {"id": str(uuid4()), "text": "Hi"}
    first = _events((await ada.koach.post("/api/conversation/turns", json=body)).text)

    again = await ada.koach.post("/api/conversation/turns", json=body)

    assert again.status_code == 200
    events = _events(again.text)
    assert events[0]["agent_turn_id"] == first[0]["agent_turn_id"]
    assert events[-1] == {
        "type": "done",
        "turn_id": first[0]["agent_turn_id"],
        "text": "Hello.",
        "offer_id": None,
    }
    assert len(seen) == 1
    assert len(await _turns(owner_engine, user_id)) == 2
    # The same ID with other words is a conflict, not a new Turn.
    other = await ada.koach.post(
        "/api/conversation/turns", json={"id": body["id"], "text": "Bye"}
    )
    assert other.status_code == 409
    assert len(await _turns(owner_engine, user_id)) == 2


async def test_resending_a_failed_turn_does_not_record_again(
    sessions, koach_model, owner_engine
):
    user_id = await _user(sessions)
    record = ToolCallPart(
        "record_entry",
        {"kind": "steps", "local_date": "2026-11-29", "value": "8000", "unit": "count"},
    )
    # The reply records with T11's service, then the model fails before it ends.
    koach_model(scripted_model(record))
    turn_id = uuid4()
    failed = await conversation.start_reply(
        sessions, _person(user_id), turn_id, "8000 steps"
    )
    assert isinstance(failed, conversation.StartedReply)
    await _settled(failed)
    assert failed.reply.events[-1]["type"] == "error"
    assert failed.reply.events[-1]["code"] == "reply_failed"
    totals = "SELECT count(*) FROM entries WHERE user_id = :u"
    assert await _scalar(owner_engine, totals, u=user_id) == 1
    entry_id = (await _tool_calls(owner_engine, user_id))[0]["result"]["entry_id"]

    seen = koach_model(scripted_model("Already recorded: 8,000 steps."))
    retried = await conversation.start_reply(
        sessions, _person(user_id), turn_id, "8000 steps"
    )
    assert isinstance(retried, conversation.StartedReply)
    await _settled(retried)

    assert retried.reply.events[-1]["type"] == "done"
    # Not recording again rests on the model reading what the failed reply did,
    # which the stub cannot show; what the server owes it is shown here: the
    # failed reply's saved call, with the entry it recorded.
    returns = [
        part
        for message in seen[0]
        for part in getattr(message, "parts", [])
        if isinstance(part, ToolReturnPart)
    ]
    assert [(r.tool_name, r.content) for r in returns] == [
        (
            "record_entry",
            {
                "status": "done",
                "entry_id": entry_id,
                "kind": "steps",
                "local_date": "2026-11-29",
            },
        )
    ]
    assert await _scalar(owner_engine, totals, u=user_id) == 1
    assert [
        (t["author"], t["status"]) for t in await _turns(owner_engine, user_id)
    ] == [
        ("person", "done"),
        ("agent", "failed"),
        ("agent", "done"),
    ]


async def test_the_reply_survives_a_dropped_connection(
    browsers, app, koach_model, gate, owner_engine
):
    """Accanto's "Load failed": the phone drops the stream; the reply still saves."""
    ada, user_id = await _signed_in(browsers)
    koach_model(scripted_model(ToolCallPart("wait_here", {}), "Saved anyway."))
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=0, lifespan="off", log_level="error")
    )
    serving = asyncio.create_task(server.serve())

    async def started() -> bool:
        return server.started

    await _wait_until(started, "the server to start")
    port = server.servers[0].sockets[0].getsockname()[1]
    try:
        phone = httpx.AsyncClient(
            base_url=f"http://127.0.0.1:{port}",
            headers={"Origin": ORIGIN},
            cookies={SIGN_IN_COOKIE: ada.koach.cookies[SIGN_IN_COOKIE]},
        )
        async with phone.stream(
            "POST",
            "/api/conversation/turns",
            json={"id": str(uuid4()), "text": "Hold on"},
        ) as stream:
            assert stream.status_code == 200
            async for line in stream.aiter_lines():
                if line.startswith("event: started"):
                    break
        await phone.aclose()

        async def dropped() -> bool:
            return not server.server_state.connections

        await _wait_until(dropped, "the server to see the connection drop")
        gate.open.set()

        async def saved() -> bool:
            return [t["status"] for t in await _turns(owner_engine, user_id)] == [
                "done",
                "done",
            ]

        await _wait_until(saved, "the reply to be saved")
        assert (await _turns(owner_engine, user_id))[1]["text"] == "Saved anyway."
    finally:
        server.should_exit = True
        await serving


async def test_shutdown_saves_running_replies_as_failed(
    sessions, koach_model, gate, owner_engine
):
    user_id = await _user(sessions)
    koach_model(scripted_model(ToolCallPart("wait_here", {}), "Never."))
    started = await conversation.start_reply(sessions, _person(user_id), uuid4(), "Hi")
    assert isinstance(started, conversation.StartedReply)

    async def reached() -> bool:
        return gate.reached == 1

    await _wait_until(reached, "the reply to start")
    await conversation.shutdown_replies()

    assert [t["status"] for t in await _turns(owner_engine, user_id)] == [
        "done",
        "failed",
    ]
    assert started.reply.events[-1]["code"] == "reply_interrupted"


async def test_a_reply_left_running_by_a_crash_reads_failed_and_unblocks(
    sessions, koach_model, owner_engine
):
    user_id = await _user(sessions)
    person, dead = uuid4(), uuid4()
    async with unit_of_work(_person(user_id), sessions) as session:
        await session.execute(
            text(
                "INSERT INTO turns (id, user_id, conversation_id,"
                " author, text, status, started_at)"
                " VALUES (:p, :u, :conversation,"
                " 'person', 'Hi', 'done', now() - interval '1 hour')"
            ),
            {
                "conversation": await koach_conversation(session, user_id),
                "p": person,
                "u": user_id,
            },
        )
        await session.execute(
            text(
                "INSERT INTO turns (id, user_id, conversation_id,"
                " author, agent_id, reply_to, status,"
                " started_at) VALUES (:d, :u, :conversation,"
                " 'agent', 'koach', :p, 'running',"
                " now() - interval '59 minutes')"
            ),
            {
                "conversation": await koach_conversation(session, user_id),
                "d": dead,
                "p": person,
                "u": user_id,
            },
        )
    conversation_id = await _scalar(
        owner_engine, f"SELECT conversation_id FROM turns WHERE id = '{person}'"
    )
    views = await conversation.read_conversation(
        sessions, _person(user_id), conversation_id
    )
    assert [v.status for v in views] == ["done", "failed"]

    koach_model(scripted_model("Back again."))
    started = await conversation.start_reply(
        sessions, _person(user_id), uuid4(), "Hello?"
    )
    assert isinstance(started, conversation.StartedReply)
    await _settled(started)
    assert [t["status"] for t in await _turns(owner_engine, user_id)] == [
        "done",
        "failed",
        "done",
        "done",
    ]


async def test_the_box_caps_replies_running_at_once(
    browsers, sessions, koach_model, gate, monkeypatch, owner_engine
):
    ada, ada_id = await _signed_in(browsers)
    koach_model(scripted_model("Hi."))
    monkeypatch.setattr(conversation, "MAX_CONCURRENT_REPLIES", 0)
    refused = await ada.koach.post(
        "/api/conversation/turns", json={"id": str(uuid4()), "text": "Hi"}
    )
    assert refused.status_code == 503
    assert refused.json()["error"]["code"] == "agent_busy"
    assert await _turns(owner_engine, ada_id) == []

    # Two Users at once with one slot left: the slot is held across the
    # awaits before the reply registers, so exactly one starts.
    koach_model(scripted_model(ToolCallPart("wait_here", {}), "Done."))
    monkeypatch.setattr(conversation, "MAX_CONCURRENT_REPLIES", 1)
    grace_id = await _user(sessions, "grace@example.test")
    results = await asyncio.gather(
        conversation.start_reply(sessions, _person(ada_id), uuid4(), "One"),
        conversation.start_reply(sessions, _person(grace_id), uuid4(), "Two"),
        return_exceptions=True,
    )
    started = [r for r in results if isinstance(r, conversation.StartedReply)]
    assert len(started) == 1
    assert [
        type(r) for r in results if not isinstance(r, conversation.StartedReply)
    ] == [conversation.AgentBusyError]
    gate.open.set()
    await _settled(started[0])


async def test_without_a_model_key_nothing_is_saved(
    browsers, monkeypatch, owner_engine
):
    from koach.services.models import ModelKeyRequiredError

    ada, user_id = await _signed_in(browsers)

    def no_key(role, key):
        raise ModelKeyRequiredError("no key")

    monkeypatch.setattr("koach.services.models.resolve_model", no_key)
    refused = await ada.koach.post(
        "/api/conversation/turns", json={"id": str(uuid4()), "text": "Hi"}
    )
    assert refused.status_code == 409
    assert refused.json()["error"]["code"] == "model_key_required"
    assert await _turns(owner_engine, user_id) == []


async def test_the_model_sees_the_last_day_at_most_ten_turns(
    sessions, koach_model, owner_engine
):
    user_id = await _user(sessions)
    async with unit_of_work(_person(user_id), sessions) as session:
        await session.execute(
            text(
                "INSERT INTO turns (id, user_id, conversation_id,"
                " author, text, status, started_at)"
                " VALUES (:id, :u, :conversation,"
                " 'person', 'Yesterday morning', 'done',"
                " now() - interval '25 hours')"
            ),
            {
                "conversation": await koach_conversation(session, user_id),
                "id": uuid4(),
                "u": user_id,
            },
        )
        for index in range(12):
            await session.execute(
                text(
                    "INSERT INTO turns (id, user_id, conversation_id,"
                    " author, text, status, started_at)"
                    " VALUES (:id, :u, :conversation, 'person', :t, 'done',"
                    " now() - make_interval(mins => 60 - :i))"
                ),
                {
                    "conversation": await koach_conversation(session, user_id),
                    "id": uuid4(),
                    "u": user_id,
                    "t": f"Earlier {index}",
                    "i": index,
                },
            )
    seen = koach_model(scripted_model("Noted."))
    started = await conversation.start_reply(sessions, _person(user_id), uuid4(), "Now")
    assert isinstance(started, conversation.StartedReply)
    await _settled(started)

    # Without each message's sent line (T82).
    prompts = [
        SENT_LINE.sub("", part.content)
        for message in seen[0]
        for part in getattr(message, "parts", [])
        if type(part).__name__ == "UserPromptPart"
    ]
    # Ten Turns in all: the nine latest earlier ones, then this one.
    assert prompts == [f"Earlier {i}" for i in range(3, 12)] + ["Now"]


async def test_a_later_turn_replays_what_an_earlier_read_returned(
    sessions, koach_model
):
    # Replayed with references only, a read looked empty, and the next reply
    # took back the answer it had given from it (5.7).
    user_id = await _user(sessions)
    koach_model(scripted_model(ToolCallPart("read_profile", {}), "You use US units."))
    first = await conversation.start_reply(
        sessions, _person(user_id), uuid4(), "My units?"
    )
    assert isinstance(first, conversation.StartedReply)
    await _settled(first)

    seen = koach_model(scripted_model("Noted."))
    second = await conversation.start_reply(
        sessions, _person(user_id), uuid4(), "Thanks"
    )
    assert isinstance(second, conversation.StartedReply)
    await _settled(second)

    [replayed] = [
        part.content
        for message in seen[0]
        for part in getattr(message, "parts", [])
        if isinstance(part, ToolReturnPart)
    ]
    assert replayed["reply"] == {
        "time_zone": "America/New_York",
        "units": "us",
        "agent_mode": "apply_directly",
        "external_agent_mode": "apply_directly",
        **test_auth.UNSET_PROFILE_FIELDS,
    }
    assert replayed["read_at"].endswith("UTC; may be out of date")
    assert "shortened_for_replay" not in replayed


async def test_a_read_cut_for_replay_says_it_was_read_in_full(
    sessions, koach_model, monkeypatch
):
    # Replayed cut, a long read's figures were disowned by the next reply (5.7).
    monkeypatch.setattr("koach.services.tools.REPLY_CAP", 20)
    user_id = await _user(sessions)
    koach_model(scripted_model(ToolCallPart("read_profile", {}), "You use US units."))
    first = await conversation.start_reply(
        sessions, _person(user_id), uuid4(), "My units?"
    )
    assert isinstance(first, conversation.StartedReply)
    await _settled(first)

    seen = koach_model(scripted_model("Noted."))
    second = await conversation.start_reply(
        sessions, _person(user_id), uuid4(), "Were those from my profile?"
    )
    assert isinstance(second, conversation.StartedReply)
    await _settled(second)

    [replayed] = [
        part.content
        for message in seen[0]
        for part in getattr(message, "parts", [])
        if isinstance(part, ToolReturnPart)
    ]
    assert list(replayed).index("shortened_for_replay") < list(replayed).index("reply")
    assert "full result" in replayed["shortened_for_replay"]


# --- tool calls and writes ----------------------------------------------------


async def test_an_entry_and_its_tool_call_commit_together(
    sessions, catalog, gate, owner_engine
):
    user_id = await _user(sessions)
    turn = uuid4()
    async with unit_of_work(_person(user_id), sessions) as session:
        await session.execute(
            text(
                "INSERT INTO turns (id, user_id, conversation_id,"
                " author, agent_id, status)"
                " VALUES (:t, :u, :conversation, 'agent', 'koach', 'done')"
            ),
            {
                "conversation": await koach_conversation(session, user_id),
                "t": turn,
                "u": user_id,
            },
        )
    arguments = {"day": "2026-11-29", "value": "8000", "fail_after_insert": True}

    failed = await call_tool(
        sessions, _agent(user_id), turn, 0, "record_total", arguments, catalog
    )

    assert failed.status == "failed"
    totals = "SELECT count(*) FROM test_day_totals WHERE user_id = :u"
    assert await _scalar(owner_engine, totals, u=user_id) == 0
    assert [
        (c["status"], c["result"]) for c in await _tool_calls(owner_engine, user_id)
    ] == [("failed", {"error": "bad_request"})]

    arguments["fail_after_insert"] = False
    done = await call_tool(
        sessions, _agent(user_id), turn, 1, "record_total", arguments, catalog
    )
    assert done.status == "done"
    assert await _scalar(owner_engine, totals, u=user_id) == 1
    # The write and its tool call are one transaction in the audit log.
    transactions = await _scalar(
        owner_engine,
        "SELECT count(DISTINCT transaction_id) FROM audit_log WHERE operation ="
        " 'INSERT' AND (table_name = 'test_day_totals' OR (table_name ="
        " 'tool_calls' AND after->>'status' = 'done'))",
    )
    assert transactions == 1
    # Running the same call again returns the original and writes nothing.
    again = await call_tool(
        sessions, _agent(user_id), turn, 1, "record_total", arguments, catalog
    )
    assert (again.status, again.result) == ("done", done.result)
    assert gate.writes == 2  # the failed call and the first done one, not the repeat
    assert await _scalar(owner_engine, totals, u=user_id) == 1


async def test_read_only_refuses_writes_and_stores_nothing(
    sessions, catalog, owner_engine
):
    user_id = await _user(sessions)
    await change_agent_mode(sessions, _person(user_id), "read_only")
    turn = uuid4()
    async with unit_of_work(_person(user_id), sessions) as session:
        await session.execute(
            text(
                "INSERT INTO turns (id, user_id, conversation_id,"
                " author, agent_id, status)"
                " VALUES (:t, :u, :conversation, 'agent', 'koach', 'done')"
            ),
            {
                "conversation": await koach_conversation(session, user_id),
                "t": turn,
                "u": user_id,
            },
        )
    write = await call_tool(
        sessions,
        _agent(user_id),
        turn,
        0,
        "record_total",
        {"day": "2026-11-29", "value": "8000"},
        catalog,
    )
    read = await call_tool(
        sessions, _agent(user_id), turn, 1, "read_profile", {}, catalog
    )

    assert (write.status, write.reply) == ("failed", {"error": "agent_mode_read_only"})
    assert (read.status, read.reply["agent_mode"]) == ("done", "read_only")
    assert (
        await _scalar(
            owner_engine,
            "SELECT count(*) FROM test_day_totals WHERE user_id = :u",
            u=user_id,
        )
        == 0
    )


async def test_koach_says_read_only_when_its_write_is_refused(
    sessions, koach_model, owner_engine
):
    user_id = await _user(sessions)
    await change_agent_mode(sessions, _person(user_id), "read_only")
    seen = koach_model(
        scripted_model(
            ToolCallPart("record_total", {"day": "2026-11-29", "value": "8000"}),
            "Your agent mode is Read only, so I didn't record that.",
        )
    )
    started = await conversation.start_reply(
        sessions, _person(user_id), uuid4(), "8000 steps"
    )
    assert isinstance(started, conversation.StartedReply)
    await _settled(started)

    tool_events = [e for e in started.reply.events if e["type"] == "tool_call"]
    assert [(e["tool"], e["status"]) for e in tool_events] == [
        ("record_total", "failed")
    ]
    # The refusal reached the model as the tool's answer.
    returns = [p for p in seen[1][-1].parts if isinstance(p, ToolReturnPart)]
    assert returns[0].content == {"error": "agent_mode_read_only"}
    # And its instructions stated the mode.
    assert "Read only" in (seen[0][-1].instructions or "")
    assert await _scalar(owner_engine, "SELECT count(*) FROM test_day_totals") == 0


async def test_a_batch_past_the_tool_call_cap_runs_up_to_it_and_still_replies(
    sessions, koach_model, owner_engine
):
    # One response asking for more calls than a reply may make, as a model does
    # for a month of weights: the reply once failed before any of them ran.
    user_id = await _user(sessions)
    batch = [
        ToolCallPart("record_total", {"day": f"2026-12-{day:02}", "value": "8000"})
        for day in range(1, conversation.MAX_TOOL_CALLS + 3)
    ]
    seen = koach_model(scripted_model(batch, "Recorded 20; send the last 2 again."))
    started = await conversation.start_reply(
        sessions, _person(user_id), uuid4(), "my steps this month"
    )
    assert isinstance(started, conversation.StartedReply)
    await _settled(started)

    turns = await _turns(owner_engine, user_id)
    assert [(t["author"], t["status"]) for t in turns] == [
        ("person", "done"),
        ("agent", "done"),
    ]
    assert turns[1]["text"] == "Recorded 20; send the last 2 again."
    calls = await _tool_calls(owner_engine, user_id)
    assert [c["status"] for c in calls] == ["done"] * conversation.MAX_TOOL_CALLS
    assert (
        await _scalar(owner_engine, "SELECT count(*) FROM test_day_totals")
        == conversation.MAX_TOOL_CALLS
    )
    # The calls past the cap reached the model as refusals, not as recorded.
    returns = [p for p in seen[1][-1].parts if isinstance(p, ToolReturnPart)]
    assert [r.content.get("error") for r in returns[-3:]] == [
        None,
        "tool_call_limit",
        "tool_call_limit",
    ]


async def test_the_conversation_pages_back_with_before(
    browsers, sessions, owner_engine
):
    ada, user_id = await _signed_in(browsers)
    async with unit_of_work(_person(user_id), sessions) as session:
        for minutes in (30, 20, 10):
            await session.execute(
                text(
                    "INSERT INTO turns (id, user_id, conversation_id,"
                    " author, text, status, started_at)"
                    " VALUES (:id, :u, :conversation, 'person', :t, 'done',"
                    " now() - make_interval(mins => :m))"
                ),
                {
                    "conversation": await koach_conversation(session, user_id),
                    "id": uuid4(),
                    "u": user_id,
                    "t": f"{minutes} ago",
                    "m": minutes,
                },
            )
    [listed] = (await ada.koach.get("/api/conversations")).json()["conversations"]
    path = f"/api/conversations/{listed['id']}"
    latest = (await ada.koach.get(f"{path}?limit=2")).json()["turns"]
    assert [t["text"] for t in latest] == ["20 ago", "10 ago"]
    older = (
        await ada.koach.get(
            path,
            params={"before": latest[0]["started_at"], "limit": 2},
        )
    ).json()["turns"]
    assert [t["text"] for t in older] == ["30 ago"]
    # A time without its zone would be read in the server's zone: refused.
    naive = await ada.koach.get(path, params={"before": "2026-11-29T10:00:00"})
    assert naive.status_code == 422


async def test_koach_records_a_measurement_linked_to_its_tool_call(
    browsers, koach_model, owner_engine
):
    ada, user_id = await _signed_in(browsers)
    koach_model(
        scripted_model(
            ToolCallPart(
                "record_entry",
                {
                    "kind": "body_weight",
                    "local_date": "2026-11-29",
                    "value": "185.4",
                    "unit": "lb",
                },
            ),
            "Recorded 185.4 lb for today.",
        )
    )
    sent = await ada.koach.post(
        "/api/conversation/turns",
        json={"id": str(uuid4()), "text": "I weighed 185.4 lb this morning"},
    )
    events = _events(sent.text)
    agent_turn = UUID(events[0]["agent_turn_id"])
    call = next(e for e in events if e["type"] == "tool_call")
    # Its ID is derived from the Turn and the position, so a rerun finds it.
    assert call == {
        "type": "tool_call",
        "position": 0,
        "tool": "record_entry",
        "status": "done",
        "entry_id": str(uuid5(agent_turn, "0")),
        "skill_id": None,
        "offer_id": None,
        "chart": None,
        "question": None,
        "options": None,
    }
    entry = (await ada.koach.get(f"/api/entries/{call['entry_id']}")).json()
    assert (entry["source"], entry["agent_id"], entry["agent_name"]) == (
        "agent",
        "koach",
        "Koach",
    )
    # Stored in kg, exactly (constitution 6.2), and not marked as an estimate.
    assert entry["measurement"] == {
        "kind": "body_weight",
        "value": "84.096025398",
        "estimated": [],
    }
    linked = await _scalar(
        owner_engine,
        "SELECT entry_id FROM tool_calls WHERE turn_id = :t",
        t=agent_turn,
    )
    assert str(linked) == call["entry_id"]
    # The entry and its tool call were one transaction.
    assert (
        await _scalar(
            owner_engine,
            "SELECT count(DISTINCT transaction_id) FROM audit_log WHERE"
            " table_name IN ('entries', 'measurements', 'tool_calls')"
            " AND operation = 'INSERT'",
        )
        == 1
    )


async def test_read_only_refuses_record_entry_and_stores_no_entry(
    sessions, owner_engine
):
    user_id = await _user(sessions)
    await change_agent_mode(sessions, _person(user_id), "read_only")
    turn = uuid4()
    async with unit_of_work(_person(user_id), sessions) as session:
        await session.execute(
            text(
                "INSERT INTO turns (id, user_id, conversation_id,"
                " author, agent_id, status)"
                " VALUES (:t, :u, :conversation, 'agent', 'koach', 'done')"
            ),
            {
                "conversation": await koach_conversation(session, user_id),
                "t": turn,
                "u": user_id,
            },
        )
    refused = await call_tool(
        sessions,
        _agent(user_id),
        turn,
        0,
        "record_entry",
        {"kind": "steps", "local_date": "2026-11-29", "value": "8000", "unit": "count"},
    )
    assert (refused.status, refused.reply) == (
        "failed",
        {"error": "agent_mode_read_only"},
    )
    assert (
        await _scalar(
            owner_engine, "SELECT count(*) FROM entries WHERE user_id = :u", u=user_id
        )
        == 0
    )


async def test_a_loaded_skill_is_named_by_its_id_in_the_stream_and_the_conversation(
    browsers, koach_model, sessions
):
    """The "Looked at skill …" line re-reads the skill by this reference (TDD 8b)."""
    from koach.services.agent_skills import create_skill

    ada, user_id = await _signed_in(browsers)
    skill = await create_skill(
        sessions,
        Actor(user_id=user_id, source="person", interface="web"),
        skill_id=uuid4(),
        name="Deload week",
        when_to_use="When I say it is a deload week",
        instructions="Halve every working set.",
    )
    koach_model(
        scripted_model(
            ToolCallPart("load_skill", {"skill_id": str(skill.id)}),
            "Halving your sets.",
        )
    )
    sent = await ada.koach.post(
        "/api/conversation/turns", json={"id": str(uuid4()), "text": "Deload week"}
    )
    streamed = next(e for e in _events(sent.text) if e["type"] == "tool_call")
    assert (streamed["tool"], streamed["skill_id"]) == ("load_skill", str(skill.id))
    read = await all_turns(ada.koach)
    assert read[-1]["tool_calls"][0]["skill_id"] == str(skill.id)
    # Other calls carry no skill.
    assert streamed["entry_id"] is None
