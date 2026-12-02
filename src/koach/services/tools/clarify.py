"""The built-in agent's clarifying question (AGT-9, AGT-10, TDD 5.7).

`ask_clarifying_question` is the built-in agent's one tool with no API
operation, so it is not in the catalog and the MCP server never offers it: an
external agent asks in its own app (AGT-2a). It is the agent's output tool, so
asking ends the Turn. The question is saved as a tool call holding the question
and its options, and the person's answer, tapped or typed, is the next Turn.
Asking writes nothing of the person's, so Read only allows it.
"""

from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from koach.models.conversation import ToolCall
from koach.services.tools import ToolCallResult, saved_row
from koach.services.unit_of_work import Actor, unit_of_work

NAME = "ask_clarifying_question"
DESCRIPTION = (
    "Ask the person one question, with two to four short answers to tap, when "
    "the answer would materially change an estimate, such as the amount of rice "
    "or oil, or which meal a listed food belongs to. This ends your reply; "
    "their answer is their next message. Ask about an estimate at most once "
    "per entry, and never about what you can estimate well."
)

Option = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)
]


class ClarifyingQuestion(BaseModel):
    """One question and its tappable answers."""

    model_config = ConfigDict(extra="forbid")

    question: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
    ]
    options: list[Option] = Field(min_length=2, max_length=4)


def question_of(call: ToolCall | ToolCallResult) -> ClarifyingQuestion | None:
    """The question a saved tool call asked; None for every other tool.

    Only a saved row holds one: a catalog call's result never asks.
    """
    if not isinstance(call, ToolCall) or call.tool != NAME or not call.arguments:
        return None
    # Written by `save_question` from a validated question.
    return ClarifyingQuestion.model_construct(**call.arguments)


async def save_question(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    turn_id: UUID,
    position: int,
    asked: ClarifyingQuestion,
) -> ToolCall:
    """Save the question as the Turn's tool call at `position`."""
    row = saved_row(
        actor, turn_id, position, NAME, asked.model_dump(mode="json"), "done", {}
    )
    async with unit_of_work(actor, sessions) as session:
        session.add(row)
    return row
