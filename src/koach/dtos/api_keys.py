"""API key DTOs (T21, TDD 8a). The key itself is in a response only once."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StringConstraints

KeyName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)
]


class ApiKeyIn(BaseModel):
    """Create a key named for its external agent, such as "Claude Code"."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    name: KeyName


class ApiKeyOut(BaseModel):
    id: UUID
    name: str
    created_at: datetime
    # Updated at most once an hour.
    last_used_at: datetime | None
    revoked_at: datetime | None


class CreatedApiKeyOut(ApiKeyOut):
    """The created key; `key` is null when the create was a repeat."""

    key: str | None


class ConnectionOut(ApiKeyOut):
    """An app connected through OAuth (R3, ADR 0011): a key row with a client.

    `client_host` published the client's metadata; it shows beside the name,
    which the person chose on the consent page. Never a token.
    """

    client_host: str


class ApiKeysOut(BaseModel):
    keys: list[ApiKeyOut]
    connections: list[ConnectionOut]
