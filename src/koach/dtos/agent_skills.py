"""Skill DTOs (TDD 8b, AGT-24).

A name is at most 60 characters, `when_to_use` at most 300 and the
instructions at most 20,000. The list leaves out each skill's instructions;
reading one skill returns them.
"""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from koach.models.agent_instructions import (
    SKILL_INSTRUCTIONS_MAX,
    SKILL_NAME_MAX,
    SKILL_WHEN_TO_USE_MAX,
)

SkillName = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=SKILL_NAME_MAX),
]
WhenToUse = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=SKILL_WHEN_TO_USE_MAX
    ),
]
SkillInstructions = Annotated[str, Field(max_length=SKILL_INSTRUCTIONS_MAX)]


class SkillIn(BaseModel):
    """A new skill, with a client-chosen ID."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    name: SkillName
    when_to_use: WhenToUse
    instructions: SkillInstructions
    enabled: bool = True


class SkillEdit(BaseModel):
    """The fields to change, and the revision they were edited from.

    A field left out keeps its value.
    """

    model_config = ConfigDict(extra="forbid")

    expected_revision: Annotated[int, Field(ge=0)]
    name: SkillName | None = None
    when_to_use: WhenToUse | None = None
    instructions: SkillInstructions | None = None
    enabled: bool | None = None


class SkillSummaryOut(BaseModel):
    id: UUID
    name: str
    when_to_use: str
    enabled: bool
    revision: int
    created_at: datetime


class SkillsOut(BaseModel):
    """Live skills, on and off, by name."""

    skills: list[SkillSummaryOut]


class SkillOut(SkillSummaryOut):
    instructions: str
