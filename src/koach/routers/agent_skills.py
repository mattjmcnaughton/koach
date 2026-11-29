"""Skills (T30, TDD 8b): the person reads and writes them in the browser.

Agents read them through the catalog's `list_skills` and `load_skill`. The
writes are on `PERSON_ONLY`: `CurrentUserDep` refuses any `Authorization`
header, and the services refuse every actor that is not the person on the web.
"""

from uuid import UUID

from fastapi import APIRouter, Response, status

from koach.dependencies import CurrentUserDep, Sessions
from koach.dtos.agent_skills import (
    SkillEdit,
    SkillIn,
    SkillOut,
    SkillsOut,
    SkillSummaryOut,
)
from koach.middleware import request_id
from koach.models.agent_instructions import AgentSkill
from koach.services import agent_skills
from koach.services.auth import CurrentUser
from koach.services.unit_of_work import Actor

router = APIRouter(prefix="/api/agent/skills", tags=["instructions and skills"])


def _person(user: CurrentUser) -> Actor:
    return Actor(
        user_id=user.user_id,
        source="person",
        interface="web",
        request_id=request_id.get(),
    )


def _out(skill: AgentSkill) -> SkillOut:
    return SkillOut.model_validate(skill, from_attributes=True)


@router.get("")
async def read_skills(
    user: CurrentUserDep, sessions: Sessions, response: Response
) -> SkillsOut:
    """The person's skills, on and off, by name, without their instructions."""
    response.headers["Cache-Control"] = "no-store"
    found = await agent_skills.list_skills(sessions, user.user_id)
    return SkillsOut(
        skills=[
            SkillSummaryOut.model_validate(skill, from_attributes=True)
            for skill in found
        ]
    )


@router.get("/{skill_id}")
async def read_skill(
    skill_id: UUID, user: CurrentUserDep, sessions: Sessions, response: Response
) -> SkillOut:
    """One skill with its instructions."""
    response.headers["Cache-Control"] = "no-store"
    return _out(await agent_skills.get_skill(sessions, user.user_id, skill_id))


@router.post("")
async def create_skill(
    body: SkillIn, user: CurrentUserDep, sessions: Sessions
) -> SkillOut:
    """Save a new skill. A live skill's name, ignoring case, is `409 skill_exists`."""
    skill = await agent_skills.create_skill(
        sessions,
        _person(user),
        skill_id=body.id,
        name=body.name,
        when_to_use=body.when_to_use,
        instructions=body.instructions,
        enabled=body.enabled,
    )
    return _out(skill)


@router.patch("/{skill_id}")
async def edit_skill(
    skill_id: UUID, body: SkillEdit, user: CurrentUserDep, sessions: Sessions
) -> SkillOut:
    """Change a skill, or turn it off or on, edited from `expected_revision`."""
    skill = await agent_skills.edit_skill(
        sessions,
        _person(user),
        skill_id,
        expected_revision=body.expected_revision,
        name=body.name,
        when_to_use=body.when_to_use,
        instructions=body.instructions,
        enabled=body.enabled,
    )
    return _out(skill)


@router.delete("/{skill_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_skill(
    skill_id: UUID, user: CurrentUserDep, sessions: Sessions
) -> None:
    """Delete a skill; its name is free again. Deleting again changes nothing."""
    await agent_skills.delete_skill(sessions, _person(user), skill_id)
