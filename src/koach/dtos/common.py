"""Shared text normalization primitives for API DTOs."""

from typing import Annotated

from pydantic import BeforeValidator, Field


def trim_text(value: object) -> object:
    return value.strip() if isinstance(value, str) else value


def optional_text(value: object) -> object:
    value = trim_text(value)
    return None if value == "" else value


OptionalLongText = Annotated[
    Annotated[str, Field(max_length=2000)] | None,
    BeforeValidator(optional_text),
]
