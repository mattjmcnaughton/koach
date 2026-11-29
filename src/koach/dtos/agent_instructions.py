"""Instructions DTOs (TDD 8b, AGT-23): the text and the revision it was edited from."""

from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from koach.models.agent_instructions import INSTRUCTIONS_MAX


class InstructionsIn(BaseModel):
    """The whole text, replacing what is saved, and the revision it was edited from."""

    model_config = ConfigDict(extra="forbid")

    text: Annotated[str, Field(max_length=INSTRUCTIONS_MAX)]
    expected_revision: Annotated[int, Field(ge=0)]


class InstructionsOut(BaseModel):
    """Empty at revision 0, with no `updated_at`, until the first save."""

    text: str
    revision: int
    updated_at: datetime | None
