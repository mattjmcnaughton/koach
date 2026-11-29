"""Skills: named instructions the person writes, which an agent loads when a
request matches (TDD 8b, AGT-24, ADR 0008).

Every agent reads them; only the person creates, edits, turns off or deletes
one. An agent offers those changes with `create_skill`, `edit_skill` and
`delete_skill`, which are always drafted (TDD R2 6.6), and each write here
refuses every agent actor except one with `offer_id` set, which only the
person's Apply and drafting's rolled-back dry run create. Like Instructions,
a skill can shape how an agent works, never what the agent mode lets it do.

Repeat-safe (constitution 3.4):
- a create takes a client-chosen ID, so repeating it returns the original, and
  the same ID with other input is `409 conflict`;
- a live skill's name is unique per User ignoring case, as `409 skill_exists`.
  Writes of one User's skills take an advisory lock before checking, so two
  saves of one name at once give one skill and one `skill_exists`, and the
  partial unique index stands behind it;
- an edit names the revision it was made from, and one from any other revision
  is `409 stale_revision`; an edit that changes nothing writes nothing;
- deleting is soft, and deleting again changes nothing. A deleted skill's name
  can be used again.

The text is never logged or traced (constitution 8.2).
"""

import re
from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import func, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from koach.domain.prompt_blocks import SkillLine
from koach.errors import AppError, NotFoundError
from koach.models.agent_instructions import AgentSkill
from koach.repositories.base import ConflictError, UserRepository
from koach.services.agent_instructions import StaleRevisionError
from koach.services.profile import require_person_or_offer
from koach.services.unit_of_work import Actor, unit_of_work

_SPACES = re.compile(r"\s+")


class SkillExistsError(AppError):
    status_code = 409
    code = "skill_exists"

    def __init__(self) -> None:
        super().__init__("You already have a skill with this name.")


class _Skills(UserRepository[AgentSkill]):
    model = AgentSkill


def clean_name(name: str) -> str:
    """A name as stored and compared: trimmed, with single spaces."""
    return _SPACES.sub(" ", name).strip()


async def list_skills(
    sessions: async_sessionmaker[AsyncSession], user_id: UUID
) -> Sequence[AgentSkill]:
    """The User's live skills, on and off, by name."""
    async with sessions() as session:
        skills = _Skills(session, user_id)
        return (
            await session.scalars(skills.select().order_by(func.lower(AgentSkill.name)))
        ).all()


async def enabled_skills(
    sessions: async_sessionmaker[AsyncSession], user_id: UUID
) -> list[SkillLine]:
    """The skills an agent may use: those the person has turned on, by name."""
    return [
        SkillLine(s.id, s.name, s.when_to_use)
        for s in await list_skills(sessions, user_id)
        if s.enabled
    ]


async def get_skill(
    sessions: async_sessionmaker[AsyncSession], user_id: UUID, skill_id: UUID
) -> AgentSkill:
    async with sessions() as session:
        skill = await _Skills(session, user_id).get(skill_id)
    if skill is None:
        raise NotFoundError()
    return skill


async def _lock_names(session: AsyncSession, user_id: UUID) -> None:
    """Serialize this User's skill writes until the transaction ends."""
    await session.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
        {"key": f"agent_skills:{user_id}"},
    )


async def _check_name_free(
    session: AsyncSession, user_id: UUID, name: str, skill_id: UUID
) -> None:
    clash = await session.scalar(
        _Skills(session, user_id)
        .select()
        .where(func.lower(AgentSkill.name) == name.lower(), AgentSkill.id != skill_id)
    )
    if clash is not None:
        raise SkillExistsError()


async def create_skill(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    *,
    skill_id: UUID,
    name: str,
    when_to_use: str,
    instructions: str,
    enabled: bool = True,
) -> AgentSkill:
    """Save a new skill: the person, or an agent's offer they apply."""
    require_person_or_offer(actor)
    name = clean_name(name)
    async with unit_of_work(actor, sessions) as session:
        await _lock_names(session, actor.user_id)
        await _check_name_free(session, actor.user_id, name, skill_id)
        skill = await _Skills(session, actor.user_id).create(
            skill_id,
            name=name,
            when_to_use=when_to_use,
            instructions=instructions,
            enabled=enabled,
        )
        # `create` compares only columns without a default, so check this one.
        if skill.enabled != enabled:
            raise ConflictError(f"{skill_id} already exists with different input")
        return skill


async def edit_skill(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    skill_id: UUID,
    *,
    expected_revision: int,
    name: str | None = None,
    when_to_use: str | None = None,
    instructions: str | None = None,
    enabled: bool | None = None,
) -> AgentSkill:
    """Change a skill, edited from `expected_revision`; None keeps a field."""
    require_person_or_offer(actor)
    cleaned = None if name is None else clean_name(name)
    given: dict[str, str | bool | None] = {
        "name": cleaned,
        "when_to_use": when_to_use,
        "instructions": instructions,
        "enabled": enabled,
    }
    async with unit_of_work(actor, sessions) as session:
        await _lock_names(session, actor.user_id)
        skill = await session.scalar(
            _Skills(session, actor.user_id)
            .select()
            .where(AgentSkill.id == skill_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if skill is None:
            raise NotFoundError()
        changes = {
            field: value
            for field, value in given.items()
            if value is not None and getattr(skill, field) != value
        }
        if not changes:
            return skill
        if skill.revision != expected_revision:
            raise StaleRevisionError()
        if cleaned is not None and "name" in changes:
            await _check_name_free(session, actor.user_id, cleaned, skill_id)
        for field, value in changes.items():
            setattr(skill, field, value)
        skill.revision += 1
        await session.flush()
        return skill


async def delete_skill(
    sessions: async_sessionmaker[AsyncSession], actor: Actor, skill_id: UUID
) -> None:
    """Soft-delete a skill; deleting again, or another User's, does nothing."""
    require_person_or_offer(actor)
    async with unit_of_work(actor, sessions) as session:
        await _Skills(session, actor.user_id).soft_delete(skill_id)
