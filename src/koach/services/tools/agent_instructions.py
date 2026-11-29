"""Instructions and skills in the catalog: agents read them, and offer changes.

TDD 8b, ADR 0008. `read_instructions`, `list_skills` and `load_skill` are reads,
so they work in every agent mode, for the built-in agent and over MCP alike.

`edit_instructions`, `create_skill`, `edit_skill` and `delete_skill` are on
`ALWAYS_OFFERS` (TDD R2 6.6, D31): in Ask first and Apply directly alike they
are drafted, never run, and Read only refuses them. Their `run` is reached only
by drafting's rolled-back dry run and by the person's Apply, each with the
offer on the actor. The services refuse any other agent actor, so an agent
changes these only when the person applies its offer.

The person's text reaches the model wrapped as `{"person_text": ...}`: inside a
JSON string nothing in it can break out, and the key is its own, sent only by
these tools, so a note in the log, which arrives as `untrusted_text`, cannot
pass for a skill (constitution 4.3). A tool call keeps references only: what
was read and its ID or revision, never the text (constitution 8.2).
"""

from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, Field, PlainSerializer

from koach.dtos.agent_skills import SkillInstructions, SkillName, WhenToUse
from koach.errors import AppError
from koach.models.agent_instructions import INSTRUCTIONS_MAX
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
    # What edit_skill names as expected_revision.
    revision: int


class SkillsReply(BaseModel):
    skills: list[SkillSummary]


async def _list_skills(context: ToolCallContext, _: ListSkillsIn) -> ToolOutcome:
    listed = await agent_skills.list_skills(context.sessions, context.actor.user_id)
    found = [s for s in listed if s.enabled]
    return ToolOutcome(
        reply=SkillsReply(
            skills=[
                SkillSummary(
                    id=s.id, name=s.name, when_to_use=s.when_to_use, revision=s.revision
                )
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
    revision: int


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
            revision=skill.revision,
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


# --- the writes, always offered (TDD R2 6.6) ----------------------------------


class EditInstructionsIn(ToolInput):
    # The whole Markdown text, replacing what is saved.
    text: Annotated[str, Field(max_length=INSTRUCTIONS_MAX)]
    # read_instructions' revision, so an edit by hand since refuses the offer.
    expected_revision: Annotated[int, Field(ge=0)]


class RevisionReply(BaseModel):
    revision: int


async def _edit_instructions(
    context: ToolCallContext, body: EditInstructionsIn
) -> ToolOutcome:
    saved = await agent_instructions.save_instructions(
        context.sessions, context.actor, body.text, body.expected_revision
    )
    return ToolOutcome(
        reply=RevisionReply(revision=saved.revision),
        result={"instructions_revision": saved.revision},
    )


EDIT_INSTRUCTIONS = CatalogTool(
    name="edit_instructions",
    description=(
        "Offer the person new Instructions: the whole Markdown text, replacing "
        "theirs, with the revision read_instructions returned. Always an offer: "
        "nothing changes until they apply it."
    ),
    operation="PUT /api/agent/instructions",
    input=EditInstructionsIn,
    run=_edit_instructions,
    writes=True,
)


class CreateSkillIn(ToolInput):
    name: SkillName
    when_to_use: WhenToUse
    # Markdown: how to work when the skill is loaded.
    instructions: SkillInstructions


class SkillIdReply(BaseModel):
    skill_id: UUID


async def _create_skill(context: ToolCallContext, body: CreateSkillIn) -> ToolOutcome:
    skill_id = context.derived_id()
    await agent_skills.create_skill(
        context.sessions,
        context.actor,
        skill_id=skill_id,
        name=body.name,
        when_to_use=body.when_to_use,
        instructions=body.instructions,
    )
    return ToolOutcome(
        reply=SkillIdReply(skill_id=skill_id), result={"skill_id": str(skill_id)}
    )


CREATE_SKILL = CatalogTool(
    name="create_skill",
    description=(
        "Offer the person a new skill: a name, when to use it, and its "
        "instructions in Markdown. Always an offer: nothing changes until they "
        "apply it."
    ),
    operation="POST /api/agent/skills",
    input=CreateSkillIn,
    run=_create_skill,
    writes=True,
    creates=True,
)


class EditSkillIn(ToolInput):
    skill_id: UUID
    # load_skill's or list_skills' revision of it.
    expected_revision: Annotated[int, Field(ge=0)]
    name: SkillName | None = None
    when_to_use: WhenToUse | None = None
    instructions: SkillInstructions | None = None
    enabled: bool | None = None


async def _edit_skill(context: ToolCallContext, body: EditSkillIn) -> ToolOutcome:
    await agent_skills.edit_skill(
        context.sessions,
        context.actor,
        body.skill_id,
        expected_revision=body.expected_revision,
        name=body.name,
        when_to_use=body.when_to_use,
        instructions=body.instructions,
        enabled=body.enabled,
    )
    return ToolOutcome(
        reply=SkillIdReply(skill_id=body.skill_id),
        result={"skill_id": str(body.skill_id)},
    )


EDIT_SKILL = CatalogTool(
    name="edit_skill",
    description=(
        "Offer a change to one of the person's skills, with the revision you "
        "read; a field left out keeps its value. Always an offer: nothing "
        "changes until they apply it."
    ),
    operation="PATCH /api/agent/skills/{skill_id}",
    input=EditSkillIn,
    run=_edit_skill,
    writes=True,
)


class DeleteSkillIn(ToolInput):
    skill_id: UUID


async def _delete_skill(context: ToolCallContext, body: DeleteSkillIn) -> ToolOutcome:
    # One deleted since it was offered refuses the offer, so the person sees why.
    await agent_skills.get_skill(context.sessions, context.actor.user_id, body.skill_id)
    await agent_skills.delete_skill(context.sessions, context.actor, body.skill_id)
    return ToolOutcome(
        reply=SkillIdReply(skill_id=body.skill_id),
        result={"skill_id": str(body.skill_id)},
    )


DELETE_SKILL = CatalogTool(
    name="delete_skill",
    description=(
        "Offer deleting one of the person's skills. Always an offer: nothing "
        "changes until they apply it."
    ),
    operation="DELETE /api/agent/skills/{skill_id}",
    input=DeleteSkillIn,
    run=_delete_skill,
    writes=True,
    deletes=True,
)

INSTRUCTION_TOOLS = (
    READ_INSTRUCTIONS,
    LIST_SKILLS,
    LOAD_SKILL,
    EDIT_INSTRUCTIONS,
    CREATE_SKILL,
    EDIT_SKILL,
    DELETE_SKILL,
)
INSTRUCTION_WRITES = frozenset(
    t.name for t in (EDIT_INSTRUCTIONS, CREATE_SKILL, EDIT_SKILL, DELETE_SKILL)
)
