"""The stub model: deterministic replies for tests and local development.

`stub_model()` is what the configured value `stub` resolves to. It answers each
request with a reply keyed on a stable hash of the latest user prompt, and
fails when that prompt contains `FORCE_FAILURE`, so an end-to-end test can
force a model failure without a script. A prompt that contains `STUB_CALLS`
followed by a JSON list of `{"tool", "args"}` makes those tool calls first,
then replies as usual once their results are back, so an end-to-end test can
draft an offer through Ask first without a script. `STUB_REPLY` followed by
text to the end of its line is the reply instead of the hashed one. A Turn
with no prompt of the person's, such as a suggestion (TDD R2 7), takes these
cues from the person's Instructions in the agent's instructions, so an
end-to-end test can drive one through the app's own routes.

`scripted_model(...)` replays a fixed sequence of steps, one per model request,
so a test drives an agent's tool calls and replies exactly:

    model = scripted_model(
        ToolCallPart("record_entry", {"kind": "meal"}),  # the agent runs the tool
        "Recorded your lunch.",                          # then replies
    )
    with agent.override(model=model):
        ...

A step is a text reply, one `ToolCallPart`, or a list of parts sent
together: tool calls, optionally with `TextPart` words before them. A
script is consumed across every run on the model, so one model can
play a conversation of several Turns. Both run and stream modes are supported.
"""

import hashlib
import json
import re
from collections import deque
from collections.abc import AsyncIterator, Callable, Sequence
from functools import cache

from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models.function import (
    AgentInfo,
    DeltaToolCall,
    DeltaToolCalls,
    FunctionModel,
)

FORCE_FAILURE = "[force-model-failure]"
STUB_CALLS = "[stub-calls]"
STUB_REPLY = "[stub-reply]"

Step = str | ToolCallPart | Sequence[ToolCallPart | TextPart]


class StubModelError(RuntimeError):
    """The stub cannot answer: a forced failure, or a script that does not fit."""


def scripted_model(*steps: Step) -> FunctionModel:
    """A model that answers request N with step N, and fails once they run out."""
    remaining = deque(steps)

    def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        if not remaining:
            raise StubModelError(
                f"the script's {len(steps)} steps are used up; "
                "the agent made another model request"
            )
        step = remaining.popleft()
        if isinstance(step, str):
            return ModelResponse(parts=[TextPart(step)])
        parts = [step] if isinstance(step, ToolCallPart) else list(step)
        known = {tool.name for tool in [*info.function_tools, *info.output_tools]}
        for call in parts:
            if isinstance(call, ToolCallPart) and call.tool_name not in known:
                raise StubModelError(
                    f"the script calls {call.tool_name!r}, which the agent does "
                    f"not have; its tools are {sorted(known)}"
                )
        return ModelResponse(parts=parts)

    return _function_model(respond, "stub-scripted")


@cache
def stub_model() -> FunctionModel:
    """The model the configured value `stub` resolves to."""

    def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        prompt = _latest_user_text(messages)
        # A Turn the person did not prompt, such as a suggestion, takes its
        # cues from the instructions, where the person's Instructions are.
        cues = prompt if _cued(prompt) else info.instructions or ""
        if FORCE_FAILURE in cues:
            raise StubModelError("forced model failure")
        if STUB_CALLS in cues and not _answers_calls(messages):
            return ModelResponse(parts=_calls(cues))
        if STUB_REPLY in cues:
            reply = cues.split(STUB_REPLY, 1)[1].lstrip().splitlines()[0]
            return ModelResponse(parts=[TextPart(reply)])
        digest = hashlib.sha256(prompt.encode()).hexdigest()[:8]
        return ModelResponse(parts=[TextPart(f"Stub reply {digest}.")])

    return _function_model(respond, "stub")


def _function_model(
    respond: Callable[[list[ModelMessage], AgentInfo], ModelResponse], name: str
) -> FunctionModel:
    """A model that runs `respond`, and streams the same response in deltas."""

    async def stream(
        messages: list[ModelMessage], info: AgentInfo
    ) -> AsyncIterator[str | DeltaToolCalls]:
        for index, part in enumerate(respond(messages, info).parts):
            if isinstance(part, TextPart):
                # Split at word starts, so the deltas join back to the text.
                for chunk in re.split(r"(?<=\s)(?=\S)", part.content):
                    yield chunk
            elif isinstance(part, ToolCallPart):
                yield {
                    index: DeltaToolCall(
                        name=part.tool_name, json_args=part.args_as_json_str()
                    )
                }

    return FunctionModel(respond, stream_function=stream, model_name=name)


def _calls(prompt: str) -> list[ToolCallPart]:
    """The tool calls a prompt names after `STUB_CALLS`, as a JSON list."""
    named = prompt.split(STUB_CALLS, 1)[1]
    try:
        calls, _ = json.JSONDecoder().raw_decode(named.lstrip())
        return [ToolCallPart(c["tool"], c.get("args", {})) for c in calls]
    except (ValueError, TypeError, KeyError) as error:
        raise StubModelError(f"{STUB_CALLS} needs a JSON list of calls") from error


def _answers_calls(messages: list[ModelMessage]) -> bool:
    """Whether the latest request carries tool results (a retry is one too)."""
    latest = messages[-1] if messages else None
    return isinstance(latest, ModelRequest) and any(
        isinstance(p, ToolReturnPart) for p in latest.parts
    )


def _cued(text: str) -> bool:
    return any(cue in text for cue in (FORCE_FAILURE, STUB_CALLS, STUB_REPLY))


def _latest_user_text(messages: list[ModelMessage]) -> str:
    # Only this Turn's prompt counts, so an earlier Turn's sentinel in the
    # history does not fire again.
    for message in reversed(messages):
        if not isinstance(message, ModelRequest):
            continue
        for part in reversed(message.parts):
            if isinstance(part, UserPromptPart):
                if isinstance(part.content, str):
                    return part.content
                return " ".join(c for c in part.content if isinstance(c, str))
    return ""
