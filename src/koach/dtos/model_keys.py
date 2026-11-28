"""Model key DTOs (T19a, ADR 0007): the key goes in once and never comes out."""

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, SecretStr


class ModelKeyIn(BaseModel):
    """An OpenRouter key to save as the User's own."""

    # SecretStr keeps it out of reprs. No length or pattern rule here: the
    # service checks it, so a refusal never goes through validation errors.
    key: SecretStr


class ModelKeyOut(BaseModel):
    """The User's key as they may see it: its source and last four characters.

    `source` is null without a key. A provisioned key carries its spend limit
    in US dollars and when it resets (`null`: never, the limit is for all time).
    """

    source: Literal["own", "provisioned"] | None
    hint: str | None
    limit_usd: Decimal | None
    limit_reset: Literal["daily", "weekly", "monthly"] | None
