"""The stub model: deterministic replies for tests and local development.

`stub_model()` is what the configured value `stub` resolves to. It answers each
request with a reply keyed on a stable hash of the latest user prompt, and
fails when that prompt contains `FORCE_FAILURE`, so an end-to-end test can
force a model failure without a script.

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
    UserPromptPart,
)
from pydantic_ai.models.function import (
    AgentInfo,
    DeltaToolCall,
    DeltaToolCalls,
    FunctionModel,
)

FORCE_FAILURE = "[force-model-failure]"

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
        if FORCE_FAILURE in prompt:
            raise StubModelError("forced model failure")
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
