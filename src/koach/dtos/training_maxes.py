"""Training max and resolved percentage load DTOs (T47, TDD R2 5.4, D9).

A training max goes in as `{load: {value, unit}}` and comes out in kg. A
percentage set target comes out with `resolved`: its basis (`training_max` or
`estimated_one_rep_max`), the basis in kg and the exact load in kg, or all
`null` when nothing is known ("75% of 1RM, no recent sets"). Rounding is for
display only (Q7 default, awaiting Matt).
"""

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from koach.domain.percent_load import Basis
from koach.dtos.training import LoadIn


class TrainingMaxIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    load: LoadIn


class TrainingMaxOut(BaseModel):
    exercise_id: UUID
    effective_from: date
    load_kg: Decimal
    created_at: datetime


class TrainingMaxesOut(BaseModel):
    exercise_id: UUID
    training_maxes: list[TrainingMaxOut]


class ResolvedLoadOut(BaseModel):
    """What a percentage resolves to; every field `null` when it is unknown."""

    basis: Basis | None
    basis_kg: Decimal | None
    load_kg: Decimal | None
