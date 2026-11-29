"""Progression rule DTOs (T50, TDD R2 5.6, D30).

A rule's scope is exactly one of `activity_type`, `system_id` or
`workout_exercise_id` (an exercise in a template, from a template read's
`exercises[].id`). Out, the scope also says its `kind` and, for a template's
exercise, the template and the exercise it names. The text is the person's
words, at most 1,000 characters.
"""

from datetime import datetime
from typing import TYPE_CHECKING, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from koach.domain.progression_rules import MAX_TEXT, Rule, RuleScope, ScopeKind
from koach.domain.training import ActivityType

if TYPE_CHECKING:
    from koach.services.progression_rules import SessionRules


class ScopeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    activity_type: ActivityType | None = None
    system_id: UUID | None = None
    workout_exercise_id: UUID | None = None

    @model_validator(mode="after")
    def _one(self) -> Self:
        given = [self.activity_type, self.system_id, self.workout_exercise_id]
        if sum(v is not None for v in given) != 1:
            raise ValueError(
                "give exactly one of activity_type, system_id or workout_exercise_id"
            )
        return self

    def given(self) -> RuleScope:
        return RuleScope(
            activity_type=self.activity_type,
            system_id=self.system_id,
            workout_exercise_id=self.workout_exercise_id,
        )


class ProgressionRuleIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # The rule's ID when its scope has none yet; else that rule keeps its own.
    id: UUID
    scope: ScopeIn
    text: str = Field(min_length=1, max_length=MAX_TEXT)


class ScopeOut(BaseModel):
    kind: ScopeKind
    activity_type: ActivityType | None
    system_id: UUID | None
    workout_exercise_id: UUID | None
    # For a template's exercise: that template and the exercise.
    template_id: UUID | None
    exercise_id: UUID | None


class ProgressionRuleOut(BaseModel):
    id: UUID
    scope: ScopeOut
    text: str
    created_at: datetime


class ProgressionRulesOut(BaseModel):
    rules: list[ProgressionRuleOut]


class ExerciseRuleOut(BaseModel):
    exercise_id: UUID
    # The most specific rule that fits; its scope says where it came from.
    rule: ProgressionRuleOut | None


class SessionRulesOut(BaseModel):
    session_id: UUID
    activity_type: ActivityType
    planned_workout_id: UUID | None
    exercises: list[ExerciseRuleOut]


def rule_out(rule: Rule) -> ProgressionRuleOut:
    return ProgressionRuleOut(
        id=rule.id,
        scope=ScopeOut(
            kind=rule.kind,
            activity_type=rule.activity_type,
            system_id=rule.system_id,
            workout_exercise_id=rule.workout_exercise_id,
            template_id=rule.template_id,
            exercise_id=rule.exercise_id,
        ),
        text=rule.text,
        created_at=rule.created_at,
    )


def session_rules_out(found: "SessionRules") -> SessionRulesOut:
    return SessionRulesOut(
        session_id=found.session_id,
        activity_type=found.activity_type,
        planned_workout_id=found.planned_workout_id,
        exercises=[
            ExerciseRuleOut(
                exercise_id=f.exercise_id,
                rule=None if f.rule is None else rule_out(f.rule),
            )
            for f in found.exercises
        ],
    )
