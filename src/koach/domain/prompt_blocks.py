"""Fenced blocks for the person's text in the built-in agent's instructions.

TDD 8b, constitution 4.3, following accanto's AGENT.md and skills blocks. The
person's Instructions go in a `<person_instructions>` block and their enabled
skills in a `<skills>` block. Any spelling of either tag inside the text,
opening or closing, in any case and with any spaces or attributes, becomes
`[redacted]`, so the text cannot close its block, or open the other one, and
pass for the rules around it.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal
from uuid import UUID

# What a person's Turn may start (TDD R2 6.6): a fixed paragraph for that
# Turn's instructions, in `agents/instructions.py`.
Starter = Literal["interview_instructions", "draft_skill"]

INSTRUCTIONS_TAG = "person_instructions"
SKILLS_TAG = "skills"
REDACTED = "[redacted]"

# Either tag: `<`, optional `/`, the name, then anything up to `>`.
_TAGS = re.compile(
    rf"<\s*/?\s*(?:{INSTRUCTIONS_TAG}|{SKILLS_TAG})\b[^>]*>", re.IGNORECASE
)


@dataclass(frozen=True)
class SkillLine:
    """One enabled skill as the Turn lists it: its ID, name and when to use it."""

    id: UUID
    name: str
    when_to_use: str


def redact_tags(text: str) -> str:
    """Replace every spelling of the block tags, until none is left.

    Repeated, so a tag that only forms once an inner one is replaced, such as
    `<skil<skills>ls>`, is replaced too.
    """
    while True:
        replaced = _TAGS.sub(REDACTED, text)
        if replaced == text:
            return text
        text = replaced


def instructions_block(text: str) -> str:
    """The person's Instructions, fenced; empty when they have written none."""
    body = redact_tags(text.strip())
    if not body:
        return ""
    return f"<{INSTRUCTIONS_TAG}>\n{body}\n</{INSTRUCTIONS_TAG}>"


def skills_block(skills: Iterable[SkillLine]) -> str:
    """One line per enabled skill, fenced; empty when there are none.

    Each line is folded onto one line, so a name or `when_to_use` cannot start
    a line of its own.
    """
    lines = [
        redact_tags(" ".join(f"- {s.id}: {s.name}: {s.when_to_use}".split()))
        for s in skills
    ]
    if not lines:
        return ""
    return "\n".join([f"<{SKILLS_TAG}>", *lines, f"</{SKILLS_TAG}>"])
