"""API shapes for reusable workout templates."""

from __future__ import annotations

import uuid  # noqa: TC003
from datetime import datetime  # noqa: TC003
from typing import Annotated, Any, Self

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, model_validator

from koach.dtos.training import ActivityType, validate_prescription


def _trim(value: object) -> object:
    return value.strip() if isinstance(value, str) else value


TemplateName = Annotated[
    str,
    BeforeValidator(_trim),
    Field(strict=True, min_length=1, max_length=120),
]


class ClosedModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class TemplateCreate(ClosedModel):
    name: TemplateName
    activity_type: ActivityType
    prescription: dict[str, Any]

    @model_validator(mode="after")
    def validate_document(self) -> Self:
        self.prescription = validate_prescription(
            self.activity_type, self.prescription
        ).to_storage()
        return self


class TemplateUpdate(ClosedModel):
    name: TemplateName | None = None
    activity_type: ActivityType | None = None
    prescription: dict[str, Any] | None = None

    @model_validator(mode="after")
    def validate_change(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("at least one template field is required")
        if "name" in self.model_fields_set and self.name is None:
            raise ValueError("name cannot be null")
        document_fields = {"activity_type", "prescription"}
        if self.model_fields_set & document_fields:
            if not document_fields <= self.model_fields_set:
                raise ValueError(
                    "activity_type and prescription must be provided together"
                )
            if self.activity_type is None or self.prescription is None:
                raise ValueError("activity_type and prescription cannot be null")
            self.prescription = validate_prescription(
                self.activity_type, self.prescription
            ).to_storage()
        return self


class TemplateDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    activity_type: ActivityType
    prescription: dict[str, Any]
    archived_at: datetime | None
