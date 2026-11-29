"""The conversation's DTOs and its stream events (ADR 0004, TDD 9).

The stream events are published as OpenAPI components, so the frontend's
types are generated with the rest. A stream carries `tool_call`, `offer` and
`text` events, then exactly one terminal `done` or `error`.
"""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    RootModel,
    StringConstraints,
    model_validator,
)

from koach.domain.prompt_blocks import Starter
from koach.dtos.offers import OfferOut
from koach.models.profiles import AgentMode

# Base64 characters a Turn's photo may take: about 6 MB of image.
MAX_PHOTO_BASE64 = 8_000_000


class TurnIn(BaseModel):
    """The person's Turn, with a client-chosen ID so a resend runs nothing twice.

    `photo` is a meal photo as base64 (JPEG, PNG or WebP), passed to the model
    and never kept (AGT-6). A Turn has words, a photo or both. `starter` adds a
    fixed paragraph to this Turn's instructions: the Instructions interview, or
    drafting a skill with Koach (TDD R2 6.6); the client sends it again with
    each answer while the interview runs.
    """

    model_config = ConfigDict(extra="forbid")

    id: UUID
    text: Annotated[str, StringConstraints(strip_whitespace=True, max_length=4000)]
    photo: (
        Annotated[str, StringConstraints(min_length=1, max_length=MAX_PHOTO_BASE64)]
        | None
    ) = None
    starter: Starter | None = None

    @model_validator(mode="after")
    def _words_or_photo(self) -> "TurnIn":
        if not self.text and self.photo is None:
            raise ValueError("a Turn needs words or a photo")
        return self


class ToolCallOut(BaseModel):
    """One tool call, as references: what it read or recorded, never a copy."""

    position: int
    tool: str
    status: Literal["done", "failed"]
    entry_id: UUID | None
    # The skill a `load_skill` call read, re-read by ID for its name (TDD 8b).
    skill_id: UUID | None = None
    # An `ask_clarifying_question` call's question and the answers to tap (5.7).
    question: str | None = None
    options: list[str] | None = None
    # The offer this call drafted into, instead of writing (TDD R2 6.2).
    offer_id: UUID | None = None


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
    # The agent Turn's offer, shown at its Turn (TDD R2 6.5).
    offer: OfferOut | None = None
    # `suggestion`: an agent Turn Koach started on its own (TDD R2 7).
    kind: Literal["reply", "suggestion"] = "reply"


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
    question: str | None = None
    options: list[str] | None = None
    # The offer this call drafted into, instead of writing (TDD R2 6.2).
    offer_id: UUID | None = None


class OfferEventLine(BaseModel):
    position: int
    line: str


class OfferEvent(BaseModel):
    """A drafted write joined the Turn's offer; it opens when the Turn is done."""

    type: Literal["offer"] = "offer"
    offer_id: UUID
    lines: list[OfferEventLine]


class TextEvent(BaseModel):
    """A piece of the reply text; the pieces join to the saved text."""

    type: Literal["text"] = "text"
    delta: str


class DoneEvent(BaseModel):
    """Terminal: the reply is saved as `done`."""

    type: Literal["done"] = "done"
    turn_id: UUID
    text: str
    # The Turn's offer, now open, when it drafted one.
    offer_id: UUID | None = None


class ErrorEvent(BaseModel):
    """Terminal: the reply is saved as `failed`; resending the Turn tries again."""

    type: Literal["error"] = "error"
    code: str
    message: str


StreamEvent = Annotated[
    StartedEvent | ToolCallEvent | OfferEvent | TextEvent | DoneEvent | ErrorEvent,
    Field(discriminator="type"),
]


class StreamEventOut(RootModel[StreamEvent]):
    """One event of the stream, published so its types are generated."""
