"""The conversation's DTOs and its stream events (ADR 0004, TDD 9).

The stream events are published as OpenAPI components, so the frontend's
types are generated with the rest. A stream carries `tool_call` and `text`
events, then exactly one terminal `done` or `error`.
"""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, RootModel, StringConstraints

from koach.models.profiles import AgentMode


class TurnIn(BaseModel):
    """The person's Turn, with a client-chosen ID so a resend runs nothing twice."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    text: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)
    ]


class ToolCallOut(BaseModel):
    """One tool call, as references: what it read or recorded, never a copy."""

    position: int
    tool: str
    status: Literal["done", "failed"]
    entry_id: UUID | None
    # The skill a `load_skill` call read, re-read by ID for its name (TDD 8b).
    skill_id: UUID | None = None


class TurnOut(BaseModel):
    id: UUID
    author: Literal["person", "agent"]
    agent_id: str | None
    # "Koach", or the name of the external agent's API key (LOG-2).
    agent_name: str | None
    reply_to: UUID | None
    text: str | None
    photo_sent: bool
    # `running` past the whole-reply timeout reads as `failed` (TDD 5.7).
    status: Literal["running", "done", "failed"]
    started_at: datetime
    tool_calls: list[ToolCallOut]


class ConversationOut(BaseModel):
    """Turns oldest first, and the agent mode shown beside the conversation."""

    turns: list[TurnOut]
    agent_mode: AgentMode


class AgentModeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    agent_mode: AgentMode


class AgentModeOut(BaseModel):
    agent_mode: AgentMode


# --- stream events ------------------------------------------------------------


class StartedEvent(BaseModel):
    """First: the saved person's Turn and the agent Turn now running."""

    type: Literal["started"] = "started"
    person_turn_id: UUID
    agent_turn_id: UUID


class ToolCallEvent(BaseModel):
    """A tool call as it is saved, for its quiet line (AGT-2)."""

    type: Literal["tool_call"] = "tool_call"
    position: int
    tool: str
    status: Literal["done", "failed"]
    entry_id: UUID | None
    skill_id: UUID | None = None


class TextEvent(BaseModel):
    """A piece of the reply text; the pieces join to the saved text."""

    type: Literal["text"] = "text"
    delta: str


class DoneEvent(BaseModel):
    """Terminal: the reply is saved as `done`."""

    type: Literal["done"] = "done"
    turn_id: UUID
    text: str


class ErrorEvent(BaseModel):
    """Terminal: the reply is saved as `failed`; resending the Turn tries again."""

    type: Literal["error"] = "error"
    code: str
    message: str


StreamEvent = Annotated[
    StartedEvent | ToolCallEvent | TextEvent | DoneEvent | ErrorEvent,
    Field(discriminator="type"),
]


class StreamEventOut(RootModel[StreamEvent]):
    """One event of the stream, published so its types are generated."""
