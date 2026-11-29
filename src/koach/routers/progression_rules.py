"""Progression rules (T50, TRN-9, SEA-9): the person's, from the browser.

Agents reach the same services through the tool catalog
(services/tools/progression_rules.py). A rule is the person's words; the agent
follows it and names it (AGT-15).
"""

from uuid import UUID

from fastapi import APIRouter, Response, status

from koach.dependencies import CurrentUserDep, Sessions
from koach.dtos.progression_rules import (
    ProgressionRuleIn,
    ProgressionRuleOut,
    ProgressionRulesOut,
    SessionRulesOut,
    rule_out,
    session_rules_out,
)
from koach.middleware import request_id
from koach.services import progression_rules
from koach.services.auth import CurrentUser
from koach.services.unit_of_work import Actor

router = APIRouter(prefix="/api", tags=["training"])


def _person(user: CurrentUser) -> Actor:
    return Actor(
        user_id=user.user_id,
        source="person",
        interface="web",
        request_id=request_id.get(),
    )


@router.get("/progression-rules")
async def read_progression_rules(
    user: CurrentUserDep, sessions: Sessions, response: Response
) -> ProgressionRulesOut:
    """Every progression rule, oldest first, each with its scope."""
    response.headers["Cache-Control"] = "no-store"
    found = await progression_rules.list_rules(sessions, user.user_id)
    return ProgressionRulesOut(rules=[rule_out(r) for r in found])


@router.put("/progression-rules")
async def set_progression_rule(
    body: ProgressionRuleIn, user: CurrentUserDep, sessions: Sessions
) -> ProgressionRuleOut:
    """Set the rule for a scope, replacing its text; again sets the same text."""
    written = await progression_rules.set_rule(
        sessions,
        _person(user),
        body.id,
        body.scope.given(),
        body.text,
    )
    return rule_out(written)


@router.delete("/progression-rules/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_progression_rule(
    rule_id: UUID, user: CurrentUserDep, sessions: Sessions
) -> None:
    """Remove a rule; again changes nothing."""
    await progression_rules.remove_rule(sessions, _person(user), rule_id)


@router.get("/training-sessions/{entry_id}/progression-rules")
async def read_rules_for_session(
    entry_id: UUID, user: CurrentUserDep, sessions: Sessions, response: Response
) -> SessionRulesOut:
    """For each exercise of the session, the most specific rule that fits."""
    response.headers["Cache-Control"] = "no-store"
    return session_rules_out(
        await progression_rules.rules_for_session(sessions, user.user_id, entry_id)
    )
