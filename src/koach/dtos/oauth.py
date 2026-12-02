"""OAuth consent page DTOs (T57, R3 TDD 5.4). Client text is untrusted."""

from typing import Annotated
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, StringConstraints

from koach.models.oauth_requests import RequestStatus
from koach.models.profiles import AgentMode


def _not_koach(name: str) -> str:
    # No external agent may read as the built-in agent (Q5 default, awaiting Matt).
    if name.casefold() == "koach":
        raise ValueError("Koach is the built-in agent's name; choose another")
    return name


ConnectionName = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=60),
    AfterValidator(_not_koach),
]


class OAuthRequestOut(BaseModel):
    """Who is asking and where Koach sends the person back, as plain text."""

    id: UUID
    # The client's name, cut to 60 characters; the name field's default.
    client_name: str
    # The host that published the client's metadata document.
    client_host: str
    # The host the browser returns to after answering.
    redirect_host: str
    # Every redirect is loopback: the app runs on a computer (Q13 default).
    loopback: bool
    # Outside agents' mode, which the connection will write under (T80).
    agent_mode: AgentMode
    status: RequestStatus


class ApproveIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: ConnectionName


class AnsweredOut(BaseModel):
    """Where the browser goes next: the client's redirect URI."""

    redirect_to: str
