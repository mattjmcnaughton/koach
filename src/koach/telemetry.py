"""Logfire telemetry, scrubbed of personal data before export (U12, constitution 8.2).

Every span passes through `ScrubbingSpanExporter` on its way to Logfire, after
Logfire's own secret scrubbing. It drops request attributes, keeps SQL statements
but not their parameters, and replaces image parts in model traces with
`PHOTO_MARKER`, so a trace records only that a photo was sent. Exceptions keep
their type and stack frames but not their message, and span status keeps its
code but not its text, because database errors quote the values they reject.
OAuth's secrets never reach a span: request and response headers (so every
`Location` carrying a code) are dropped, URLs lose their query strings, and the
token route reads its form body itself, so FastAPI records no argument of it
(R3 TDD 5.8). Model traces keep no conversation text (constitution 8.2): the
prompt, reply, instructions, tool arguments and results that pydantic-ai
records are dropped.
"""

import json
import re
from collections.abc import Sequence
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import logfire
from fastapi import FastAPI
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.trace import Event, ReadableSpan
from opentelemetry.sdk.trace.export import (
    BatchSpanProcessor,
    SpanExporter,
    SpanExportResult,
)
from opentelemetry.trace import Status

from koach.config import settings

PHOTO_MARKER = "photo sent"

# Values the request carried: arguments, headers, query strings and the client.
_DROPPED_KEYS = frozenset(
    {
        "values",
        "errors",
        "url.query",
        "client.address",
        "client.port",
        "net.peer.ip",
        "net.peer.port",
        "http.client_ip",
        "user_agent.original",
        "http.user_agent",
        "db.statement.parameters",
        "db.query.parameters",
        "exception.message",
        # Conversation text in pydantic-ai's spans (constitution 8.2). The agent
        # also instruments with include_content=False; this is the backstop.
        "gen_ai.input.messages",
        "gen_ai.output.messages",
        "gen_ai.system_instructions",
        "gen_ai.tool.call.arguments",
        "gen_ai.tool.call.result",
        "pydantic_ai.all_messages",
        "final_result",
        "model_request_parameters",
        "tool_arguments",
        "tool_response",
    }
)
_DROPPED_PREFIXES = (
    "fastapi.arguments.",
    "http.request.header.",
    "http.response.header.",
    "db.query.parameter.",
)
_URL_KEYS = frozenset({"http.url", "http.target", "url.full"})
_IMAGE_PART_TYPES = frozenset({"image-url", "image_url", "image"})
_LOGFIRE_REGION = re.compile(r"pylf_v\d+_(?P<region>us|eu)_")


def _is_image_part(part: dict[str, Any]) -> bool:
    if part.get("type") in _IMAGE_PART_TYPES or part.get("modality") == "image":
        return True
    media_type = part.get("media_type") or part.get("mime_type") or ""
    return isinstance(media_type, str) and media_type.startswith("image/")


def _replace_images(value: Any) -> Any:
    if isinstance(value, dict):
        if _is_image_part(value):
            return {"type": "text", "content": PHOTO_MARKER}
        return {k: _replace_images(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_replace_images(v) for v in value]
    if isinstance(value, str) and value.startswith("data:image/"):
        return PHOTO_MARKER
    return value


def _scrub_string(value: str) -> str:
    """Replace image parts in a JSON-encoded message list or a data URL."""
    if value.startswith("data:image/"):
        return PHOTO_MARKER
    if not value.startswith(("[", "{")):
        return value
    try:
        decoded = json.loads(value)
    except ValueError:
        return value
    scrubbed = _replace_images(decoded)
    return value if scrubbed == decoded else json.dumps(scrubbed)


def _frames_only(stacktrace: str) -> str:
    """Keep a traceback's headers, frames and source lines; drop every message."""
    kept: list[str] = []
    lines = stacktrace.splitlines()
    for i, line in enumerate(lines):
        if line.startswith("Traceback (most recent call last):"):
            kept.append(line)
        elif line.startswith('  File "'):
            kept.append(line)
            if i + 1 < len(lines) and lines[i + 1].startswith("    "):
                kept.append(lines[i + 1])
    return "\n".join(kept)


def _without_query(url: str) -> str:
    parts = urlsplit(url)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))


def scrub_attributes(attributes: dict[str, Any]) -> dict[str, Any]:
    """Return span or event attributes with personal data removed."""
    scrubbed: dict[str, Any] = {}
    for key, value in attributes.items():
        if key in _DROPPED_KEYS or key.startswith(_DROPPED_PREFIXES):
            continue
        if key in _URL_KEYS and isinstance(value, str):
            value = _without_query(value)
        elif key == "exception.stacktrace" and isinstance(value, str):
            value = _frames_only(value)
        elif isinstance(value, str):
            value = _scrub_string(value)
        elif isinstance(value, Sequence) and not isinstance(value, bytes):
            value = [_scrub_string(v) if isinstance(v, str) else v for v in value]
        scrubbed[key] = value
    # Logfire builds an HTTP span's message from its target, query included.
    method = scrubbed.get("http.method") or scrubbed.get("http.request.method")
    if method and "logfire.msg" in scrubbed:
        path = scrubbed.get("http.route") or scrubbed.get("url.path") or ""
        if not path and isinstance(scrubbed.get("http.target"), str):
            path = scrubbed["http.target"]
        scrubbed["logfire.msg"] = f"{method} {path}".strip()
    return scrubbed


def scrub_span(span: ReadableSpan) -> ReadableSpan:
    """Return a copy of `span` that is safe to export."""
    # Older pydantic-ai formats carry messages as gen_ai.* events.
    events = [
        Event(e.name, scrub_attributes(dict(e.attributes or {})), e.timestamp)
        for e in span.events
        if not e.name.startswith("gen_ai.")
    ]
    return ReadableSpan(
        name=span.name,
        context=span.context,
        parent=span.parent,
        resource=span.resource,
        attributes=scrub_attributes(dict(span.attributes or {})),
        events=events,
        links=span.links,
        kind=span.kind,
        status=Status(span.status.status_code),
        start_time=span.start_time,
        end_time=span.end_time,
        instrumentation_scope=span.instrumentation_scope,
    )


class ScrubbingSpanExporter(SpanExporter):
    """Scrub every span before handing it to the wrapped exporter."""

    def __init__(self, exporter: SpanExporter) -> None:
        self._exporter = exporter

    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        return self._exporter.export([scrub_span(s) for s in spans])

    def shutdown(self) -> None:
        self._exporter.shutdown()

    def force_flush(self, timeout_millis: int = 30_000) -> bool:
        return self._exporter.force_flush(timeout_millis)


def _logfire_exporter(token: str) -> OTLPSpanExporter:
    match = _LOGFIRE_REGION.match(token)
    region = match.group("region") if match else "us"
    return OTLPSpanExporter(
        endpoint=f"https://logfire-{region}.pydantic.dev/v1/traces",
        headers={"Authorization": token},
    )


def configure_telemetry(app: FastAPI) -> None:
    """Send scrubbed traces to Logfire when `LOGFIRE_TOKEN` is set."""
    if settings.logfire_token is None:
        return
    from koach.db import engine

    exporter = _logfire_exporter(settings.logfire_token.get_secret_value())
    # Logfire's own exporter cannot be scrubbed, so traces leave only through ours.
    logfire.configure(
        send_to_logfire=False,
        console=False,
        service_name="koach",
        environment=settings.environment,
        additional_span_processors=[
            BatchSpanProcessor(ScrubbingSpanExporter(exporter))
        ],
    )
    logfire.instrument_fastapi(app, request_attributes_mapper=lambda _r, _a: None)
    logfire.instrument_sqlalchemy(engine=engine)
