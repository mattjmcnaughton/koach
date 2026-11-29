"""Which outcome a plan item can take, and with what (PLAN-2, PLAN-7, TDD 5.5).

A plan item's outcome is done, partly done, skipped (with an optional reason)
or replaced, linked to the entry that happened instead. A planned workout's
done or partly done may link the training session that fulfils it; planned
rest is done with no entry, because rest has no entry kind, and training on a
rest day means the rest was replaced. The database checks what it can see in
one row (a skip has no entry, a replacement has one); the rest is here, for
the person's form and an agent's tool call alike (constitution 3.2).
"""

from typing import Literal

PlanKind = Literal["workout", "rest"]
OutcomeKind = Literal["done", "partly_done", "skipped", "replaced"]
FulfilOutcome = Literal["done", "partly_done", "replaced"]
"""What a new entry can make of the plan item it fulfils (never skipped)."""


def outcome_problem(
    kind: PlanKind, outcome: OutcomeKind, *, has_entry: bool, has_reason: bool
) -> str | None:
    """Why `outcome` doesn't fit a plan item of `kind`, or None."""
    if has_reason and outcome != "skipped":
        return "only a skip takes a reason"
    if outcome == "skipped":
        return "a skip links no entry" if has_entry else None
    if outcome == "replaced":
        return None if has_entry else "name the entry that happened instead"
    if kind == "rest":
        if outcome == "partly_done":
            return "planned rest is done, skipped or replaced"
        if has_entry:
            return "rest has no entry; training instead means it was replaced"
    return None
