"""The built-in agent records from a sentence or a meal photo (T20, TDD 8, 5.7).

Koach runs on the scripted stub model only. A photo Turn goes through the real
route: its photo carries fake GPS, and the model receives it re-encoded with no
metadata. The photo is never written to the database, the logs or the exported
spans; the Turn records `photo_count`. A clarifying question ends the Turn, and
the answer, sent with the photo again as the conversation sheet does,
continues the request (AGT-10).

A training session the agent records fulfils the one unrecorded planned
workout of its activity type on its date (`fulfils: "auto"`, D6, AGT-4); two
matches mark none and are offered to the person.
"""

import base64
import json
import logging
from decimal import Decimal
from io import BytesIO
from typing import Any
from uuid import UUID, uuid4

import pytest
import structlog
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import (
    InMemorySpanExporter,
)
from PIL import ExifTags, Image
from pydantic_ai.messages import (
    BinaryContent,
    ModelRequest,
    ModelResponse,
    TextPart,
    ToolCallPart,
    UserPromptPart,
)
from pydantic_ai.models.instrumented import InstrumentationSettings
from sqlalchemy import text

from koach.agents import koach as koach_agent
from koach.domain.dates import SENT_LINE
from koach.services import conversation
from koach.services.agent_mode import change_agent_mode
from koach.services.models_stub import scripted_model
from koach.services.unit_of_work import Actor
from koach.telemetry import ScrubbingSpanExporter
from tests.integration import test_agent_instructions, test_auth
from tests.integration.conversations import all_turns
from tests.integration.test_conversation import _events
from tests.integration.test_goal_values import FIVE_K, _add_goal
from tests.integration.test_seasons import (
    WEDNESDAY,
    _season,
    _wednesday,  # noqa: F401  (the clock, autouse)
)
from tests.unit.test_photos import CANARY, gps_photo

_scalar = test_auth._scalar
_sign_in_settings = test_auth._sign_in_settings
app = test_auth.app
browsers = test_auth.browsers
sessions = test_auth.sessions
run_turn = test_agent_instructions.run_turn
_no_reply_left_running = test_agent_instructions._no_reply_left_running
Seen = test_agent_instructions.Seen
recording = test_agent_instructions.recording

pytestmark = pytest.mark.anyio

DAY = WEDNESDAY.isoformat()
ALL_MARKS = ["amount", "calories", "protein", "carbs", "fat"]
EGGS = {"food": "Eggs", "amount": "2 large", "calories": "140", "protein": "12",
        "carbs": "1", "fat": "10", "estimated": ALL_MARKS}  # fmt: skip
TOAST = {"food": "Toast", "amount": "1 slice", "calories": "80", "protein": "3",
         "carbs": "15", "fat": "1", "labels": ["whole_grain"],
         "estimated": ALL_MARKS}  # fmt: skip
RICE_BOWL = [
    {"food": "Grilled chicken", "amount": "150 g", "calories": "250",
     "protein": "45", "carbs": "0", "fat": "6", "estimated": ALL_MARKS},
    {"food": "White rice", "amount": "1 cup", "calories": "205", "protein": "4",
     "carbs": "45", "fat": "0.5", "estimated": ALL_MARKS},
]  # fmt: skip
QUESTION = {
    "question": "About a cup of rice, or more?",
    "options": ["About a cup", "Two cups", "Half a cup"],
}


async def _signed_in(browsers):
    browser = browsers()
    await browser.sign_in("ada")
    return browser, UUID((await browser.me()).json()["user_id"])


@pytest.fixture
def koach_on(monkeypatch):
    """Run the next Turns sent to the route on this script; returns what it saw."""

    def use(*steps) -> Seen:
        seen = Seen()
        model = recording(scripted_model(*steps), seen)
        monkeypatch.setattr(conversation, "_resolve", lambda key: model)
        return seen

    return use


async def _send(browser, said: str, photo: bytes | None = None, turn=None):
    body: dict[str, Any] = {"id": str(turn or uuid4()), "text": said}
    if photo is not None:
        body["photos"] = [base64.b64encode(photo).decode()]
    sent = await browser.koach.post("/api/conversation/turns", json=body)
    assert sent.status_code == 200, sent.text
    events = _events(sent.text)
    assert events[-1]["type"] == "done", events
    return events


def _photos_sent(seen: Seen, request: int = 0) -> list[BinaryContent]:
    """The images in the newest person's prompt of the model's request."""
    prompt = [
        part
        for message in seen.messages[request]
        if isinstance(message, ModelRequest)
        for part in message.parts
        if isinstance(part, UserPromptPart)
    ][-1]
    content = prompt.content if isinstance(prompt.content, list) else []
    return [c for c in content if isinstance(c, BinaryContent)]


async def _meals(browser) -> list[dict]:
    found = await browser.koach.get(f"/api/entries?from={DAY}&to={DAY}")
    return [e for e in found.json()["entries"] if e["kind"] == "meal"]


async def _everything_stored(owner_engine) -> str:
    """Every row of every table, as text: where a photo would show if kept."""
    async with owner_engine.connect() as connection:
        tables = (
            await connection.execute(
                text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
            )
        ).scalars()
        dumped = []
        for table in tables:
            rows = await connection.execute(text(f'SELECT t::text FROM "{table}" t'))
            dumped.extend(rows.scalars())
    return "\n".join(dumped)


def _spans_text(spans) -> str:
    return json.dumps(
        [
            {
                "name": s.name,
                "attributes": dict(s.attributes or {}),
                "events": [dict(e.attributes or {}) for e in s.events],
            }
            for s in spans
        ],
        default=str,
    )


def _pieces(photo: bytes) -> list[str]:
    """Slices of a photo's base64 and hex, as storage or a log would hold it."""
    encoded = base64.b64encode(photo).decode()
    middle = len(photo) // 2
    return [encoded[100:160], encoded[-80:-20], photo[middle : middle + 24].hex()]


# --- recording from a sentence ------------------------------------------------


async def test_two_eggs_and_toast_records_a_meal_of_estimates(
    browsers, sessions, owner_engine, run_turn
):
    ada, user_id = await _signed_in(browsers)
    await run_turn(
        sessions,
        user_id,
        ToolCallPart(
            "record_meal",
            {
                "local_date": DAY,
                "description": "Two eggs and toast",
                "portions": [EGGS, TOAST],
            },
        ),  # fmt: skip
        "Recorded two eggs and toast, all estimated.",
        said="two eggs and toast",
    )
    [meal] = await _meals(ada)
    assert (meal["source"], meal["agent_id"]) == ("agent", "koach")
    portions = meal["meal"]["portions"]
    assert [p["food"] for p in portions] == ["Eggs", "Toast"]
    for portion in portions:
        assert sorted(portion["estimated"]) == sorted(ALL_MARKS), portion
    assert portions[1]["labels"] == ["whole_grain"]
    # Its totals are sums of estimates, so they read as estimates too.
    totals = meal["meal"]["totals"]
    assert Decimal(totals["calories"]) == 220
    assert "calories" in totals["estimated"]


async def test_an_agents_meal_title_names_the_food_not_how_it_was_estimated(
    browsers, sessions, run_turn
):
    ada, user_id = await _signed_in(browsers)
    shake = {"food": "Fairlife protein shake", "calories": "230", "protein": "42",
             "estimated": ["calories", "protein"]}  # fmt: skip
    story = (
        "Fairlife protein shake after workout; estimated using the Core Power "
        "shake logged yesterday."
    )
    seen = await run_turn(
        sessions,
        user_id,
        ToolCallPart(
            "record_meal",
            {"local_date": DAY, "description": story, "portions": [shake]},
        ),
        ToolCallPart(
            "record_meal",
            {
                "local_date": DAY,
                "description": "Fairlife protein shake",
                "portions": [shake],
            },
        ),
        "Recorded your Fairlife shake, estimated from yesterday's Core Power.",
        said="fairlife shake after my workout, same as the core power yesterday",
    )
    assert "the log's title" in seen.instructions()
    refused, recorded = seen.returns()
    # The refusal names the field and its limit, so the model can fix it.
    assert refused.content == {
        "error": "validation_failed",
        "message": "description: String should have at most 60 characters",
    }
    assert "error" not in str(recorded.content)
    [meal] = await _meals(ada)
    assert meal["meal"]["description"] == "Fairlife protein shake"
    # The person's own form keeps the API's longer limit.
    body = {"id": str(uuid4()), "local_date": DAY, "description": story}
    assert (await ada.koach.post("/api/meals", json=body)).status_code == 200


async def test_asked_only_to_record_lunch_it_records_it_and_offers_the_rest(
    browsers, sessions, owner_engine, run_turn
):
    ada, user_id = await _signed_in(browsers)
    profile_before = (await ada.koach.get("/api/profile")).json()
    seen = await run_turn(
        sessions,
        user_id,
        ToolCallPart("record_meal", {"local_date": DAY, "portions": RICE_BOWL}),
        "Recorded lunch. A higher protein target might suit your training; "
        "say if you want it.",
        said="record lunch: chicken and rice",
    )
    rules = seen.instructions()
    assert "offer it with offer_changes" in rules
    assert "never say an open offer is applied" in rules
    assert "Make only the writes the person asks for" in rules

    assert len(await _meals(ada)) == 1
    assert (await ada.koach.get("/api/profile")).json() == profile_before
    # The only agent writes are the meal's own rows and the Turn's.
    touched = await _scalar(
        owner_engine,
        "SELECT string_agg(DISTINCT table_name, ',' ORDER BY table_name)"
        " FROM audit_log WHERE source = 'agent'",
    )
    assert set(touched.split(",")) <= {
        "entries", "meals", "portions", "tool_calls", "turns",
    }  # fmt: skip
    reply = await _scalar(
        owner_engine,
        "SELECT text FROM turns WHERE user_id = :u AND author = 'agent'",
        u=user_id,
    )
    assert "higher protein target" in reply


async def test_record_goal_value_records_the_value_the_person_states(
    browsers, sessions, run_turn
):
    ada, user_id = await _signed_in(browsers)
    season = await _season(ada)
    five_k = await _add_goal(ada, season["id"], **FIVE_K)
    await run_turn(
        sessions,
        user_id,
        ToolCallPart(
            "record_goal_value",
            {"goal_id": five_k["id"], "on_date": DAY, "value": "26.5"},
        ),
        "Recorded 26.5 minutes for your 5 km.",
        said="ran 5k in 26:30 today",
    )
    [value] = (await ada.koach.get(f"/api/goals/{five_k['id']}/values")).json()[
        "values"
    ]
    assert (value["on_date"], Decimal(value["value"])) == (DAY, Decimal("26.5"))
    assert (value["source"], value["agent_id"]) == ("agent", "koach")


async def _planned(browser, name: str, activity_type: str) -> dict:
    made = await browser.koach.post(
        "/api/planned-workouts",
        json={"id": str(uuid4()), "local_date": DAY, "name": name,
              "activity_type": activity_type},
    )  # fmt: skip
    assert made.is_success, made.text
    return made.json()


async def _outcome(browser, plan: dict) -> dict | None:
    return (await browser.koach.get(f"/api/plan-items/{plan['id']}")).json()["outcome"]


async def test_a_recorded_session_marks_the_one_matching_planned_workout_done(
    browsers, sessions, run_turn
):
    ada, user_id = await _signed_in(browsers)
    strength = await _planned(ada, "Strength A", "strength")
    rides = [await _planned(ada, name, "ride") for name in ("Ride", "Long ride")]
    # The agent leaves `fulfils` out, so the tool sends "auto".
    await run_turn(
        sessions,
        user_id,
        ToolCallPart(
            "record_training_session",
            {"local_date": DAY, "activity_type": "strength", "duration_seconds": 3000},
        ),
        "Recorded, and marked today's Strength A done.",
        said="did my strength workout, 50 minutes",
    )
    done = await _outcome(ada, strength)
    assert done is not None
    assert (done["outcome"], done["source"], done["agent_id"]) == (
        "done", "agent", "koach",
    )  # fmt: skip
    session = (await ada.koach.get(f"/api/training-sessions/{done['entry_id']}")).json()
    assert session["duration_seconds"] == 3000
    # Two planned rides match a ride: neither is marked.
    await run_turn(
        sessions,
        user_id,
        ToolCallPart(
            "record_training_session",
            {"local_date": DAY, "activity_type": "ride", "fulfils": "auto"},
        ),
        "Recorded your ride. Which planned ride was it? Tap it on Week.",
        said="went for a ride",
    )
    assert [await _outcome(ada, ride) for ride in rides] == [None, None]


# --- meal photos --------------------------------------------------------------


@pytest.mark.parametrize("include_content", [False, True])
async def test_a_photo_reaches_the_model_without_gps_and_is_never_kept(
    browsers, koach_on, owner_engine, app_engine, monkeypatch, caplog, include_content
):
    """Production traces without content; with it on, the scrubber still holds."""
    from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor

    exported, raw = InMemorySpanExporter(), InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(ScrubbingSpanExporter(exported)))
    # Unscrubbed, to show the photo was there for the scrubber to remove.
    provider.add_span_processor(SimpleSpanProcessor(raw))
    monkeypatch.setattr(
        koach_agent.koach,
        "instrument",
        InstrumentationSettings(
            tracer_provider=provider, include_content=include_content
        ),
    )
    instrumentor = SQLAlchemyInstrumentor()
    instrumentor.instrument(engine=app_engine.sync_engine, tracer_provider=provider)
    caplog.set_level(logging.DEBUG)
    original = gps_photo(640, 480)
    ada, user_id = await _signed_in(browsers)
    seen = koach_on(
        ToolCallPart("record_meal", {"local_date": DAY, "portions": RICE_BOWL}),
        "From your photo: chicken and rice, all estimated. The photo isn't kept.",
    )
    try:
        with structlog.testing.capture_logs() as logs:
            events = await _send(ada, "lunch", original)
    finally:
        instrumentor.uninstrument()

    # The model got the photo once, re-encoded: a JPEG with no GPS or tags.
    [sent] = _photos_sent(seen)
    assert sent.media_type == "image/jpeg"
    with Image.open(BytesIO(sent.data)) as image:
        assert dict(image.getexif()) == {}
        assert image.getexif().get_ifd(ExifTags.IFD.GPSInfo) == {}
    assert CANARY.encode() not in sent.data
    assert "photo isn't kept" in events[-1]["text"]

    # The Turn records that a photo was sent, and the meal is recorded.
    person = next(t for t in await all_turns(ada.koach) if t["author"] == "person")
    assert (person["text"], person["photo_count"]) == ("lunch", 1)
    assert len(await _meals(ada)) == 1

    # Neither the photo as sent nor as given is anywhere it could be kept.
    stored = await _everything_stored(owner_engine)
    spans = exported.get_finished_spans()
    assert any(s.name.startswith("chat ") for s in spans)
    traced = _spans_text(spans)
    logged = json.dumps(logs, default=str) + caplog.text
    for piece in [*_pieces(original), *_pieces(sent.data), CANARY]:
        assert piece not in stored
        assert piece not in traced
        assert piece not in logged
    if include_content:
        # With content on, pydantic-ai traced the photo; only the scrubber removed it.
        assert base64.b64encode(sent.data).decode()[100:160] in _spans_text(
            raw.get_finished_spans()
        )


async def test_a_photo_that_cannot_be_read_is_refused_before_the_stream(
    browsers, koach_on, owner_engine
):
    ada, user_id = await _signed_in(browsers)
    koach_on()
    garbage = base64.b64encode(b"definitely not a jpeg " + CANARY.encode()).decode()
    for photo in [garbage, "%%% not base64 " + CANARY]:
        refused = await ada.koach.post(
            "/api/conversation/turns",
            json={
                "id": str(uuid4()),
                "text": "lunch",
                "photos": [photo],
            },
        )
        assert refused.status_code == 422, refused.text
        assert refused.json()["error"]["code"] == "photo_unreadable"
        # The error never echoes what was sent (U19).
        assert CANARY not in refused.text and photo not in refused.text
    empty = await ada.koach.post(
        "/api/conversation/turns", json={"id": str(uuid4()), "text": "  "}
    )
    assert empty.status_code == 422
    assert empty.json()["error"]["code"] == "validation_failed"
    assert (
        await _scalar(
            owner_engine, "SELECT count(*) FROM turns WHERE user_id = :u", u=user_id
        )
        == 0
    )


# --- clarifying questions -----------------------------------------------------


async def test_a_question_ends_the_turn_and_the_answer_continues_with_the_photo(
    browsers, koach_on, owner_engine
):
    ada, user_id = await _signed_in(browsers)
    photo = gps_photo(320, 240)
    seen = koach_on(
        ToolCallPart("ask_clarifying_question", QUESTION),
        ToolCallPart("record_meal", {"local_date": DAY, "portions": RICE_BOWL}),
        "Recorded chicken with a cup of rice. The photo isn't kept.",
    )

    asked = await _send(ada, "lunch", photo)
    # The question is the reply's last tool call, and the reply ends there.
    [question] = [e for e in asked if e["type"] == "tool_call"]
    assert question["tool"] == "ask_clarifying_question"
    assert (question["question"], question["options"]) == (
        QUESTION["question"],
        QUESTION["options"],
    )
    assert asked[-1]["text"] == ""
    assert len(seen.messages) == 1
    assert await _meals(ada) == []
    saved = await all_turns(ada.koach)
    [call] = saved[-1]["tool_calls"]
    assert (call["question"], call["options"], call["entry_id"]) == (
        QUESTION["question"],
        QUESTION["options"],
        None,
    )

    # The sheet sends the tapped answer with the photo again.
    await _send(ada, "About a cup", photo)
    history = seen.messages[1]
    # The model sees its question, the earlier Turn's photo as gone, and this one.
    asked_again = [
        part
        for message in history
        if isinstance(message, ModelResponse)
        for part in message.parts
        if isinstance(part, ToolCallPart)
    ]
    assert [(p.tool_name, p.args_as_dict()) for p in asked_again] == [
        ("ask_clarifying_question", QUESTION)
    ]
    prompts = [
        part.content
        for message in history
        if isinstance(message, ModelRequest)
        for part in message.parts
        if isinstance(part, UserPromptPart)
    ]
    # After its sent line (T82), the words and a note that the photo is gone.
    assert SENT_LINE.match(prompts[0])
    assert SENT_LINE.sub("", prompts[0]) == f"lunch\n{conversation.photo_gone(1)}"
    assert len(_photos_sent(seen, 1)) == 1
    # A reply that only asked adds no empty words to the history.
    assert not any(
        isinstance(part, TextPart) and part.content == ""
        for message in history
        if isinstance(message, ModelResponse)
        for part in message.parts
    )

    [meal] = await _meals(ada)
    assert [p["food"] for p in meal["meal"]["portions"]] == [
        "Grilled chicken",
        "White rice",
    ]
    stored = await _everything_stored(owner_engine)
    for piece in _pieces(photo):
        assert piece not in stored


async def test_read_only_still_lets_the_agent_ask(browsers, koach_on, sessions):
    ada, user_id = await _signed_in(browsers)
    await change_agent_mode(
        sessions,
        Actor(user_id=user_id, source="person", interface="web"),
        "read_only",
    )
    koach_on(ToolCallPart("ask_clarifying_question", QUESTION))
    asked = await _send(ada, "lunch")
    assert [e["tool"] for e in asked if e["type"] == "tool_call"] == [
        "ask_clarifying_question"
    ]


async def test_a_turn_id_stands_for_its_words_and_photo_whatever_its_reply(
    browsers, koach_on
):
    ada, _ = await _signed_in(browsers)
    photo = base64.b64encode(gps_photo()).decode()
    post = ada.koach.post

    async def send(turn, **body):
        return await post(
            "/api/conversation/turns", json={"id": str(turn), "text": "lunch", **body}
        )

    # Done: the same words and photo replay the saved reply, question and all,
    # without running the model; without the photo it is another Turn's input.
    seen = koach_on(ToolCallPart("ask_clarifying_question", QUESTION))
    asked = uuid4()
    first = await send(asked, photos=[photo])
    assert first.status_code == 200
    replayed = await send(asked, photos=[photo])
    assert replayed.status_code == 200
    assert len(seen.messages) == 1
    [call] = [e for e in _events(replayed.text) if e["type"] == "tool_call"]
    assert (call["question"], call["options"]) == (
        QUESTION["question"],
        QUESTION["options"],
    )
    assert (await send(asked)).status_code == 409

    # Failed: the same holds, so a retry never drops or gains the photo.
    koach_on()  # no steps: the reply fails
    failed = uuid4()
    assert _events((await send(failed)).text)[-1]["type"] == "error"
    assert (await send(failed, photos=[photo])).status_code == 409
    koach_on("Noted.")
    assert _events((await send(failed)).text)[-1]["type"] == "done"


async def test_a_question_after_a_read_takes_the_next_position_and_replays(
    browsers, koach_on
):
    ada, _ = await _signed_in(browsers)
    seen = koach_on(
        [ToolCallPart("read_usual_meals", {})],
        [
            TextPart("Lunch looks like rice. "),
            ToolCallPart("ask_clarifying_question", QUESTION),
        ],
        "Recorded.",
    )
    asked = await _send(ada, "lunch")
    assert [(e["position"], e["tool"]) for e in asked if e["type"] == "tool_call"] == [
        (0, "read_usual_meals"),
        (1, "ask_clarifying_question"),
    ]
    assert asked[-1]["text"] == "Lunch looks like rice. "
    await _send(ada, "About a cup")
    # The earlier reply replays its read, its question and its words.
    replayed = [
        (type(part).__name__, getattr(part, "tool_name", None))
        for message in seen.messages[-1]
        if isinstance(message, ModelResponse)
        for part in message.parts
    ]
    assert replayed == [
        ("ToolCallPart", "read_usual_meals"),
        ("ToolCallPart", "ask_clarifying_question"),
        ("TextPart", None),
    ]


@pytest.mark.parametrize(
    ("answer", "after"),
    [
        ("A snack later", [["Almonds"], ["Grilled chicken", "White rice"]]),
        ("With lunch", [["Grilled chicken", "White rice", "Almonds"]]),
    ],
)
async def test_a_food_list_is_recorded_as_meals_and_asks_one_point_at_a_time(
    browsers, koach_on, answer, after
):
    # T83: meals the question doesn't touch are recorded in the reply that
    # asks, before the question ends it; the answer records the ones it touches.
    ada, _ = await _signed_in(browsers)
    shake = {"food": "Protein shake", "amount": "1 scoop", "calories": "120",
             "protein": "24", "carbs": "3", "fat": "1",
             "estimated": ALL_MARKS}  # fmt: skip
    almonds = {"food": "Almonds", "amount": "1 handful", "calories": "160",
               "protein": "6", "carbs": "6", "fat": "14",
               "estimated": ALL_MARKS}  # fmt: skip
    where = {
        "question": "Were the almonds a snack of their own, or with lunch?",
        "options": ["A snack later", "With lunch"],
    }
    meal = "record_meal"

    def record(description, portions, at=None):
        args = {"local_date": DAY, "description": description, "portions": portions}
        return ToolCallPart(meal, args | ({"local_time": at} if at else {}))

    lunch = "Chicken and rice"
    on_answer = (
        [record("Almonds", [almonds]), record(lunch, RICE_BOWL)]
        if answer == "A snack later"
        else [record(lunch, [*RICE_BOWL, almonds])]
    )
    seen = koach_on(
        [
            record("Eggs and toast", [EGGS, TOAST]),
            record("Protein shake", [shake], "10:00"),
            ToolCallPart("ask_clarifying_question", where),
        ],
        on_answer,
        "Recorded the rest.",
    )

    asked = await _send(
        ada,
        "eggs and toast, then a protein shake at 10, chicken and rice for lunch, "
        "handful of almonds",
    )
    rules = seen.instructions()
    assert "split them into meals by what they said" in rules
    assert "record the meals it doesn't touch first" in rules
    assert "Never put everything in one meal to avoid asking" in rules
    calls = [(e["position"], e["tool"]) for e in asked if e["type"] == "tool_call"]
    assert calls == [(0, meal), (1, meal), (2, "ask_clarifying_question")]
    recorded = await _meals(ada)
    assert sorted((m["meal"]["description"], m["local_time"]) for m in recorded) == [
        ("Eggs and toast", None),
        ("Protein shake", "10:00:00"),
    ]

    done = await _send(ada, answer)
    assert [e["tool"] for e in done if e["type"] == "tool_call"] == [meal] * len(after)
    recorded = await _meals(ada)
    assert len(recorded) == 2 + len(after)
    foods = sorted(
        [p["food"] for p in m["meal"]["portions"]]
        for m in recorded
        if m["meal"]["description"] not in ("Eggs and toast", "Protein shake")
    )
    assert foods == sorted(after)
