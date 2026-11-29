"""Instructions and skills in the catalog: agents read them, never write them.

TDD 8b, ADR 0008. `read_instructions`, `list_skills` and `load_skill` are reads,
so they work in every agent mode, for the built-in agent and over MCP alike.
The writes are on `PERSON_ONLY` and have no tool.

The person's text reaches the model wrapped as `{"person_text": ...}`: inside a
JSON string nothing in it can break out, and the key is its own, sent only by
these tools, so a note in the log, which arrives as `untrusted_text`, cannot
pass for a skill (constitution 4.3). A tool call keeps references only: what
was read and its ID or revision, never the text (constitution 8.2).
"""

from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, PlainSerializer

from koach.errors import AppError
from koach.services import agent_instructions, agent_skills
from koach.services.tools import (
    CatalogTool,
    ToolCallContext,
    ToolInput,
    ToolOutcome,
)

# Named in the built-in agent's rules, which say to follow it within them.
PERSON_TEXT_KEY = "person_text"

PersonText = Annotated[
    str, PlainSerializer(lambda value: {PERSON_TEXT_KEY: value}, when_used="always")
]


class SkillTurnedOffError(AppError):
    status_code = 409
    code = "skill_turned_off"

    def __init__(self) -> None:
        super().__init__("The person has turned this skill off.")


# --- read_instructions --------------------------------------------------------


class ReadInstructionsIn(ToolInput):
    pass


class InstructionsReply(BaseModel):
    text: PersonText
    revision: int


async def _read_instructions(
    context: ToolCallContext, _: ReadInstructionsIn
) -> ToolOutcome:
    found = await agent_instructions.get_instructions(
        context.sessions, context.actor.user_id
    )
    return ToolOutcome(
        reply=InstructionsReply(text=found.text, revision=found.revision),
        result={"read": "instructions", "revision": found.revision},
    )


READ_INSTRUCTIONS = CatalogTool(
    name="read_instructions",
    description=(
        "The person's Instructions: how they want agents to work with them. "
        "Empty until they write some in You. Only the person changes them."
    ),
    operation="GET /api/agent/instructions",
    input=ReadInstructionsIn,
    run=_read_instructions,
    writes=False,
)


# --- list_skills --------------------------------------------------------------


class ListSkillsIn(ToolInput):
    pass


class SkillSummary(BaseModel):
    id: UUID
    name: PersonText
    when_to_use: PersonText


class SkillsReply(BaseModel):
    skills: list[SkillSummary]


async def _list_skills(context: ToolCallContext, _: ListSkillsIn) -> ToolOutcome:
    found = await agent_skills.enabled_skills(context.sessions, context.actor.user_id)
    return ToolOutcome(
        reply=SkillsReply(
            skills=[
                SkillSummary(id=s.id, name=s.name, when_to_use=s.when_to_use)
                for s in found
            ]
        ),
        result={"read": "skills"},
    )


LIST_SKILLS = CatalogTool(
    name="list_skills",
    description=(
        "The skills the person has turned on, each with its ID, name and when "
        "to use it. Load one with load_skill when a request matches."
    ),
    operation="GET /api/agent/skills",
    input=ListSkillsIn,
    run=_list_skills,
    writes=False,
)


# --- load_skill ---------------------------------------------------------------


class LoadSkillIn(ToolInput):
    skill_id: UUID


class SkillReply(BaseModel):
    id: UUID
    name: PersonText
    when_to_use: PersonText
    instructions: PersonText


async def _load_skill(context: ToolCallContext, body: LoadSkillIn) -> ToolOutcome:
    skill = await agent_skills.get_skill(
        context.sessions, context.actor.user_id, body.skill_id
    )
    if not skill.enabled:
        raise SkillTurnedOffError()
    return ToolOutcome(
        reply=SkillReply(
            id=skill.id,
            name=skill.name,
            when_to_use=skill.when_to_use,
            instructions=skill.instructions,
        ),
        result={"skill_id": str(skill.id)},
    )


LOAD_SKILL = CatalogTool(
    name="load_skill",
    description=(
        "Load one of the person's skills by its ID, before acting on a request "
        "that matches its when-to-use line."
    ),
    operation="GET /api/agent/skills/{skill_id}",
    input=LoadSkillIn,
    run=_load_skill,
    writes=False,
)

INSTRUCTION_TOOLS = (READ_INSTRUCTIONS, LIST_SKILLS, LOAD_SKILL)
