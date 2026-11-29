"""The person's multi-item changes: a preview, then a confirm (TDD R2 5.7, D26).

Changes that remove or replace several things the person did not name one by
one, such as making a date with plans an off day, are not offers. Each is two
ordinary operations, the same for the person and for agents (constitution 3.1):

1. a **preview** read returns the lines the confirmation sheet lists, their
   count, and a `basis`: the IDs the confirm would change;
2. the **confirm** write sends that `basis` back. In its transaction it works
   the preview out again; a different basis is `409 changed_since_listed`,
   naming the current one, and nothing changes. Otherwise it applies whole.

So neither the person nor an agent can remove something they were not shown.
"""

from collections.abc import Collection, Sequence
from dataclasses import dataclass
from uuid import UUID

from koach.errors import AppError, ErrorDetail


@dataclass(frozen=True)
class Preview:
    """What a confirm would change: a line per change, and the IDs it changes."""

    lines: Sequence[str]
    basis: Sequence[UUID]

    @property
    def count(self) -> int:
        return len(self.lines)


class ChangedSinceListedError(AppError):
    """The basis sent is not what the preview lists now; nothing changed.

    `details` names each ID the preview lists now, as field `basis`; read the
    preview again for its lines.
    """

    status_code = 409
    code = "changed_since_listed"

    def __init__(self, current: Preview) -> None:
        super().__init__(
            "This changed since it was listed, so nothing was changed. Review the"
            " new list.",
            [ErrorDetail(field="basis", problem=str(i)) for i in current.basis],
        )


def confirm(sent: Collection[UUID], current: Preview) -> None:
    """Refuse unless `sent` names exactly the current basis, in any order."""
    if set(sent) != set(current.basis):
        raise ChangedSinceListedError(current)
