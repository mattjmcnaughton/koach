"""Catalog tools for progression rules (T50, TRN-9, SEA-9, ADR 0008).

One tool per API operation, each calling the service that operation calls.
A rule is the person's words for how to progress: an agent sets one when the
person states it, and follows the rule `read_rules_for_session` returns,
naming it (AGT-15). Writes go through `call_tool`, so the agent mode applies
(Read only refuses them, Ask first drafts them) and the audit log names the
agent. Setting a scope's rule again sets the same text, so a repeated call
writes nothing (3.4). A rule's text reaches the model as untrusted data (4.3).
"""

from uuid import UUID

from pydantic import BaseModel, Field

from koach.domain.progression_rules import MAX_TEXT, Rule
from koach.domain.training import ActivityType
from koach.dtos.progression_rules import ScopeIn, ScopeOut, rule_out
from koach.services import progression_rules
from koach.services.tools import (
    CatalogTool,
    ToolCallContext,
    ToolInput,
    ToolOutcome,
    UntrustedText,
)


class RuleReply(BaseModel):
    id: UUID
    scope: ScopeOut
    text: UntrustedText


def _rule(found: Rule) -> RuleReply:
    out = rule_out(found)
    return RuleReply(id=out.id, scope=out.scope, text=out.text)


class ReadProgressionRulesIn(ToolInput):
    pass


class RulesReply(BaseModel):
    rules: list[RuleReply]


async def _read(context: ToolCallContext, _: ReadProgressionRulesIn) -> ToolOutcome:
    found = await progression_rules.list_rules(context.sessions, context.actor.user_id)
    return ToolOutcome(
        reply=RulesReply(rules=[_rule(r) for r in found]),
        result={"read": "progression_rules"},
    )


class SetProgressionRuleIn(ToolInput):
    """The person's rule, in their words, for one scope."""

    scope: ScopeIn
    text: str = Field(min_length=1, max_length=MAX_TEXT)


async def _set(context: ToolCallContext, body: SetProgressionRuleIn) -> ToolOutcome:
    written = await progression_rules.set_rule(
        context.sessions,
        context.actor,
        # The same Turn and position always name the same rule (5.7).
        context.derived_id(),
        body.scope.given(),
        body.text,
    )
    return ToolOutcome(reply=_rule(written), result={"rule_id": str(written.id)})


class RemoveProgressionRuleIn(ToolInput):
    rule_id: UUID


class RemovedReply(BaseModel):
    rule_id: UUID
    removed: bool


async def _remove(
    context: ToolCallContext, body: RemoveProgressionRuleIn
) -> ToolOutcome:
    await progression_rules.remove_rule(context.sessions, context.actor, body.rule_id)
    return ToolOutcome(
        reply=RemovedReply(rule_id=body.rule_id, removed=True),
        result={"rule_id": str(body.rule_id)},
    )


class ReadRulesForSessionIn(ToolInput):
    entry_id: UUID


class ExerciseRuleReply(BaseModel):
    exercise_id: UUID
    rule: RuleReply | None


class SessionRulesReply(BaseModel):
    session_id: UUID
    activity_type: ActivityType
    planned_workout_id: UUID | None
    exercises: list[ExerciseRuleReply]


async def _for_session(
    context: ToolCallContext, body: ReadRulesForSessionIn
) -> ToolOutcome:
    found = await progression_rules.rules_for_session(
        context.sessions, context.actor.user_id, body.entry_id
    )
    return ToolOutcome(
        reply=SessionRulesReply(
            session_id=found.session_id,
            activity_type=found.activity_type,
            planned_workout_id=found.planned_workout_id,
            exercises=[
                ExerciseRuleReply(
                    exercise_id=e.exercise_id,
                    rule=None if e.rule is None else _rule(e.rule),
                )
                for e in found.exercises
            ],
        ),
        result={"read": "rules_for_session", "entry_id": str(body.entry_id)},
    )


PROGRESSION_RULE_TOOLS: tuple[CatalogTool, ...] = (
    CatalogTool(
        name="read_progression_rules",
        description=(
            "The person's progression rules, each with its one scope: an activity "
            "type, a system, or an exercise in a template (`workout_exercise_id`, "
            "with its template and exercise)."
        ),
        operation="GET /api/progression-rules",
        input=ReadProgressionRulesIn,
        run=_read,
        writes=False,
    ),
    CatalogTool(
        name="set_progression_rule",
        description=(
            "Set the person's progression rule, in their words, for exactly one "
            "scope: an activity type (kept across seasons), a system (for its "
            "season), or an exercise in a template, by the `id` a template read "
            "gives each exercise. A scope has one rule: setting it again "
            "replaces the text. An exercise in a planned workout takes no rule; "
            "set it on the template's exercise."
        ),
        operation="PUT /api/progression-rules",
        input=SetProgressionRuleIn,
        run=_set,
        writes=True,
        creates=True,
    ),
    CatalogTool(
        name="remove_progression_rule",
        description="Remove a progression rule; removing it again changes nothing.",
        operation="DELETE /api/progression-rules/{rule_id}",
        input=RemoveProgressionRuleIn,
        run=_remove,
        writes=True,
        deletes=True,
    ),
    CatalogTool(
        name="read_rules_for_session",
        description=(
            "For each exercise of a training session, the most specific progression "
            "rule that fits: the rule on that exercise in the template of the "
            "planned workout it fulfils, else the rule on that workout's program's "
            "system, else the rule on its activity type, else none. Follow the "
            "rule's text and name the rule when you suggest progressing."
        ),
        operation="GET /api/training-sessions/{entry_id}/progression-rules",
        input=ReadRulesForSessionIn,
        run=_for_session,
        writes=False,
    ),
)
