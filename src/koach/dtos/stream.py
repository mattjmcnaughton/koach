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
from koach.dtos.series import SeriesOut
from koach.models.profiles import AgentMode

# Base64 characters one photo may take: about 3 MB of image. The app sends
# each scaled to the model's size, a few hundred kilobytes.
MAX_PHOTO_BASE64 = 4_000_000
MAX_PHOTOS = 4


Photo = Annotated[str, StringConstraints(min_length=1, max_length=MAX_PHOTO_BASE64)]


class TurnIn(BaseModel):
    """The person's Turn, with a client-chosen ID so a resend runs nothing twice.

    `photos` are up to four photos of anything as base64 (JPEG, PNG or WebP),
    passed to the model and never kept (AGT-6). A Turn has words, photos or
    both. `conversation_id` is the conversation it goes in, created with its
    first message under the client's ID; without it, the newest conversation
    the person started resumes if its last Turn is under 2 hours old, else a
    new one starts (ADR 0017). `starter` adds a fixed paragraph to this Turn's
    instructions: the Instructions interview, or drafting a skill with Koach
    (TDD R2 6.6); the client sends it again with each answer while it runs.
    """

    model_config = ConfigDict(extra="forbid")

    id: UUID
    text: Annotated[str, StringConstraints(strip_whitespace=True, max_length=4000)]
    photos: list[Photo] = Field(default_factory=list, max_length=MAX_PHOTOS)
    conversation_id: UUID | None = None
    starter: Starter | None = None

    @model_validator(mode="after")
    def _words_or_photo(self) -> "TurnIn":
        if not self.text and not self.photos:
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
    # A `show_chart` call's series, as it was when shown, for its card (T86).
    chart: SeriesOut | None = None


class TurnOut(BaseModel):
    id: UUID
    author: Literal["person", "agent"]
    agent_id: str | None
    # "Koach", or the name of the external agent's API key (LOG-2).
    agent_name: str | None
    reply_to: UUID | None
    text: str | None
    # How many photos came with it; Koach kept none (AGT-6).
    photo_count: int
    # `running` past the whole-reply timeout reads as `failed` (TDD 5.7).
    status: Literal["running", "done", "failed"]
    started_at: datetime
    tool_calls: list[ToolCallOut]
    # The agent Turn's offer, shown at its Turn (TDD R2 6.5).
    offer: OfferOut | None = None
    # `suggestion`: an agent Turn Koach started on its own (TDD R2 7).
    kind: Literal["reply", "suggestion"] = "reply"


StartedBy = Literal["person", "external_agent", "suggestion_run"]


class ConversationPreviewOut(BaseModel):
    """A conversation's newest words, for its row: who said them and what."""

    author: Literal["person", "agent"]
    # "Koach", or the external agent's name; None for the person.
    agent_name: str | None
    # Whose words they are: "koach" for Koach's own, whose replies are
    # Markdown (T86); an external agent's ID; None for the person.
    agent_id: str | None = None
    text: str | None
    photo_count: int


class ConversationSummaryOut(BaseModel):
    """One row of the list; preview, offers and the dot are read, not stored."""

    id: UUID
    title: str
    started_by: StartedBy
    # The external agent's key or connection name, revoked or not.
    agent_name: str | None
    created_at: datetime
    updated_at: datetime
    last_turn_at: datetime | None
    archived: bool
    preview: ConversationPreviewOut | None
    open_offers: int
    # The newest open offer's Turn and when it was drafted, to open at it.
    open_offer_turn_id: UUID | None
    open_offer_at: datetime | None
    # An agent or a suggestion added to it since the person last opened it.
    unread: bool


class ConversationsOut(BaseModel):
    """Conversations newest first, and what Tell Koach opens.

    `resume` is a conversation with a reply running, else the newest the person
    started if its last Turn is under 2 hours old; None means a new one.
    `open_offers` counts open offers across every conversation.
    """

    conversations: list[ConversationSummaryOut]
    resume: UUID | None
    open_offers: int


class ConversationPatchIn(BaseModel):
    """Rename, archive or unarchive, or mark seen; repeating sets the same."""

    model_config = ConfigDict(extra="forbid")

    title: (
        Annotated[
            str,
            StringConstraints(strip_whitespace=True, min_length=1, max_length=120),
        ]
        | None
    ) = None
    archived: bool | None = None
    seen: bool = False


class ConversationOut(BaseModel):
    """One conversation: its Turns oldest first, and the agent mode beside it:
    outside agents' own mode in an outside agent's conversation (T80)."""

    id: UUID
    title: str
    started_by: StartedBy
    archived: bool
    turns: list[TurnOut]
    agent_mode: AgentMode


class StoppedOut(BaseModel):
    """Whether a running reply was stopped; False when it had already ended."""

    stopped: bool


class AgentModeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    agent_mode: AgentMode


class ExternalAgentModeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    external_agent_mode: AgentMode


class AgentModeOut(BaseModel):
    """The built-in agent's mode, and outside agents' own mode over MCP (T80)."""

    agent_mode: AgentMode
    external_agent_mode: AgentMode


# --- stream events ------------------------------------------------------------


class StartedEvent(BaseModel):
    """First: the saved person's Turn and the agent Turn now running."""

    type: Literal["started"] = "started"
    person_turn_id: UUID
    agent_turn_id: UUID


class ToolStartEvent(BaseModel):
    """A tool call has begun, so its step shows live (T81); its `tool_call` follows."""

    type: Literal["tool_start"] = "tool_start"
    tool: str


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
    # A `show_chart` call's series, as it was when shown, for its card (T86).
    chart: SeriesOut | None = None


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
    StartedEvent
    | ToolStartEvent
    | ToolCallEvent
    | OfferEvent
    | TextEvent
    | DoneEvent
    | ErrorEvent,
    Field(discriminator="type"),
]


class StreamEventOut(RootModel[StreamEvent]):
    """One event of the stream, published so its types are generated."""
