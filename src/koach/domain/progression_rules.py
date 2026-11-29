"""Which progression rule fits each exercise of a session (TRN-9, TDD R2 5.6, D30).

For each exercise in the session, the most specific rule that fits, with the
scope it came from:
1. the rule on that exercise in the template of the planned workout the
   session fulfils;
2. else the rule on the system of that planned workout's program;
3. else the rule on the session's activity type;
4. else none.

The agent follows the rule's text and names the rule (AGT-15); there is no
rules engine. Pure: the service reads the session, what it fulfils and the
rules, and passes them in.
"""

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID

from koach.domain.training import ActivityType

ScopeKind = Literal["template_exercise", "system", "activity_type"]

# The most a rule's text holds, in characters: the person's words.
MAX_TEXT = 1_000


@dataclass(frozen=True, kw_only=True)
class RuleScope:
    """Exactly one is set (the DTO and a `CHECK` hold it)."""

    activity_type: ActivityType | None = None
    system_id: UUID | None = None
    workout_exercise_id: UUID | None = None


@dataclass(frozen=True, kw_only=True)
class Rule(RuleScope):
    """A live rule. One on a template's exercise also names that template and
    exercise, read through its workout exercise."""

    id: UUID
    text: str
    created_at: datetime
    template_id: UUID | None = None
    exercise_id: UUID | None = None

    @property
    def kind(self) -> ScopeKind:
        if self.workout_exercise_id is not None:
            return "template_exercise"
        if self.system_id is not None:
            return "system"
        return "activity_type"


@dataclass(frozen=True)
class Session:
    """What a session's rules depend on.

    `template_id` and `system_id` are those of the planned workout the session
    fulfils, and of that workout's program; `None` when it fulfils none, or
    the workout has no template or no program in a system.
    """

    activity_type: ActivityType
    # Each exercise once, in the order the session first recorded it.
    exercise_ids: Sequence[UUID]
    template_id: UUID | None = None
    system_id: UUID | None = None


@dataclass(frozen=True)
class Fit:
    exercise_id: UUID
    rule: Rule | None


def fitting(session: Session, rules: Sequence[Rule]) -> list[Fit]:
    """The most specific rule for each of the session's exercises, or none.

    Of two rules on one exercise in the template (it is in the template
    twice), the first given wins, so pass them in template order.
    """
    by_exercise: dict[UUID, Rule] = {}
    system = activity = None
    for rule in rules:
        if rule.kind == "template_exercise":
            if rule.exercise_id is not None and rule.template_id == session.template_id:
                by_exercise.setdefault(rule.exercise_id, rule)
        elif rule.kind == "system":
            if rule.system_id == session.system_id:
                system = rule
        elif rule.activity_type == session.activity_type:
            activity = rule
    return [
        Fit(exercise_id, by_exercise.get(exercise_id) or system or activity)
        for exercise_id in session.exercise_ids
    ]


def moves(
    old: Sequence[tuple[UUID, UUID]], new: Sequence[tuple[UUID, UUID]]
) -> dict[UUID, UUID | None]:
    """Where each row of a template's replaced list goes in its new list.

    Rows are `(workout_exercise_id, exercise_id)`, in list order. A row
    follows its exercise: the first time it appears in the old list to the
    first time in the new, the second to the second. One whose exercise the
    new list has fewer times goes to `None`.
    """
    nth: dict[tuple[UUID, int], UUID] = {}
    seen: dict[UUID, int] = defaultdict(int)
    for row_id, exercise_id in new:
        nth[(exercise_id, seen[exercise_id])] = row_id
        seen[exercise_id] += 1
    found: dict[UUID, UUID | None] = {}
    seen.clear()
    for row_id, exercise_id in old:
        found[row_id] = nth.get((exercise_id, seen[exercise_id]))
        seen[exercise_id] += 1
    return found
