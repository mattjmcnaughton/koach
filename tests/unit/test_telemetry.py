"""Spans are scrubbed of personal data before export (U12, constitution 8.2)."""

import json

import pytest
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import (
    InMemorySpanExporter,
)

from koach.telemetry import PHOTO_MARKER, ScrubbingSpanExporter

SECRET = "synthetic-secret"
PHOTO_BYTES = "c3ludGhldGljLXBob3Rv"  # base64 of "synthetic-photo"


@pytest.fixture
def export():
    """Record spans through the scrubbing exporter and return what it exported."""
    exported = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(ScrubbingSpanExporter(exported)))
    tracer = provider.get_tracer("test")

    def record(name, attributes, event_attributes=None):
        with tracer.start_as_current_span(name, attributes=attributes) as span:
            if event_attributes:
                span.add_event("message", event_attributes)
        (finished,) = exported.get_finished_spans()
        exported.clear()
        return finished

    return record


def test_request_attributes_are_dropped(export):
    span = export(
        "GET /entries",
        {
            "http.method": "GET",
            "http.route": "/entries",
            "http.target": f"/entries?note={SECRET}",
            "http.url": f"https://koach.example.test/entries?note={SECRET}",
            "url.query": f"note={SECRET}",
            "http.request.header.cookie": (f"koach_session={SECRET}",),
            "client.address": "203.0.113.7",
            "user_agent.original": SECRET,
            "fastapi.arguments.values": json.dumps({"note": SECRET}),
            "values": json.dumps({"note": SECRET}),
            "errors": json.dumps([{"input": SECRET}]),
            "logfire.msg": f"GET /entries ? note='{SECRET}'",
            "http.status_code": 200,
        },
    )
    attributes = dict(span.attributes or {})
    assert SECRET not in json.dumps(attributes)
    assert "203.0.113.7" not in json.dumps(attributes)
    assert attributes["http.route"] == "/entries"
    assert attributes["http.target"] == "/entries"
    assert attributes["http.url"] == "https://koach.example.test/entries"
    assert attributes["http.status_code"] == 200
    assert attributes["logfire.msg"] == "GET /entries"


def test_sql_is_kept_without_parameters(export):
    statement = "SELECT entries.id FROM entries WHERE entries.note = $1::VARCHAR"
    span = export(
        "SELECT koach",
        {
            "db.system": "postgresql",
            "db.statement": statement,
            "db.statement.parameters": f"('{SECRET}',)",
            "db.query.parameter.0": SECRET,
        },
    )
    attributes = dict(span.attributes or {})
    assert attributes["db.statement"] == statement
    assert attributes["db.system"] == "postgresql"
    assert SECRET not in json.dumps(attributes)


def test_image_parts_are_replaced_by_a_marker(export):
    # Model message attributes are dropped whole; any other attribute that
    # carries a message list or a data URL still has its images replaced.
    messages = [
        {
            "role": "user",
            "parts": [
                {"type": "text", "content": "Synthetic lunch: oats and berries"},
                {
                    "type": "blob",
                    "modality": "image",
                    "mime_type": "image/jpeg",
                    "content": PHOTO_BYTES,
                },
                {"type": "uri", "modality": "image", "uri": "https://img.test/a.jpg"},
            ],
        }
    ]
    pydantic_ai_parts = [
        {
            "kind": "request",
            "content": [{"media_type": "image/png", "data": PHOTO_BYTES}],
        }
    ]
    span = export(
        "chat koach",
        {"koach.request.parts": json.dumps(messages), "model": "synthetic"},
        event_attributes={
            "content": f"data:image/png;base64,{PHOTO_BYTES}",
            "koach.history": json.dumps(pydantic_ai_parts),
        },
    )
    parts = json.loads(str(span.attributes["koach.request.parts"]))[0]["parts"]
    assert parts[0] == {"type": "text", "content": "Synthetic lunch: oats and berries"}
    assert parts[1:] == [{"type": "text", "content": PHOTO_MARKER}] * 2
    assert span.attributes["model"] == "synthetic"
    (event,) = span.events
    assert event.attributes["content"] == PHOTO_MARKER
    nested = json.loads(str(event.attributes["koach.history"]))
    assert nested[0]["content"] == [{"type": "text", "content": PHOTO_MARKER}]
    dumped = json.dumps([dict(span.attributes), dict(event.attributes)])
    assert PHOTO_BYTES not in dumped
    assert "img.test" not in dumped


def test_exceptions_keep_type_and_frames_but_not_their_messages():
    exported = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(ScrubbingSpanExporter(exported)))
    tracer = provider.get_tracer("test")

    def insert_user():
        # A database error quotes the row it rejected, over several lines.
        raise ValueError(
            "duplicate key value violates unique constraint\n"
            f"DETAIL:  Key (email)=({SECRET}@example.test) already exists.\n"
            f"    indented continuation {SECRET}"
        )

    with pytest.raises(LookupError):  # noqa: SIM117
        with tracer.start_as_current_span("POST /entries"):
            try:
                insert_user()
            except ValueError as cause:
                raise LookupError(f"while saving {SECRET}") from cause

    (span,) = exported.get_finished_spans()
    exported_text = json.dumps(
        [dict(span.attributes or {})]
        + [dict(e.attributes or {}) for e in span.events]
        + [span.status.description, span.name]
    )
    assert SECRET not in exported_text
    assert span.status.status_code.name == "ERROR"
    (event,) = span.events
    attributes = dict(event.attributes or {})
    assert attributes["exception.type"] == "LookupError"
    assert "exception.message" not in attributes
    stacktrace = str(attributes["exception.stacktrace"])
    assert "in insert_user" in stacktrace
    assert "insert_user()" in stacktrace


@pytest.mark.parametrize("version", [2, 5, 6])
def test_model_traces_keep_no_conversation_text(version):
    # Real pydantic-ai spans with content on, so a renamed attribute fails here.
    from pydantic_ai import Agent
    from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart
    from pydantic_ai.models.function import AgentInfo, FunctionModel
    from pydantic_ai.models.instrumented import InstrumentationSettings

    exported = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(ScrubbingSpanExporter(exported)))

    def reply(messages, info: AgentInfo) -> ModelResponse:
        if len(messages) == 1:
            return ModelResponse(parts=[ToolCallPart("note", {"text": SECRET})])
        return ModelResponse(parts=[TextPart(f"reply {SECRET}")])

    agent = Agent(FunctionModel(reply), instructions=f"instructions {SECRET}")

    @agent.tool_plain
    def note(text: str) -> str:
        return f"result {SECRET}"

    settings = InstrumentationSettings(
        tracer_provider=provider, include_content=True, version=version
    )
    Agent.instrument_all(settings)
    try:
        agent.run_sync(f"prompt {SECRET}")
    finally:
        Agent.instrument_all(False)

    spans = exported.get_finished_spans()
    assert any(s.name.startswith("chat ") for s in spans)
    for span in spans:
        exported_text = json.dumps(
            [dict(span.attributes or {}), span.status.description]
            + [[e.name, dict(e.attributes or {})] for e in span.events],
            default=str,
        )
        assert SECRET not in exported_text, span.name
