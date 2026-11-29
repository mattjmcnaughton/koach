"""The User's Turns and tool calls (TDD 5.7)."""

from collections.abc import Sequence
from datetime import datetime
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert

from koach.models.conversation import ToolCall, Turn, TurnStatus
from koach.repositories.base import UserRepository


class TurnRepository(UserRepository[Turn]):
    model = Turn

    async def replies_to(self, person_turn_id: UUID) -> Sequence[Turn]:
        """The agent Turns answering a person's Turn, oldest first."""
        return (
            await self.session.scalars(
                self.select()
                .where(Turn.reply_to == person_turn_id)
                .order_by(Turn.started_at, Turn.id)
            )
        ).all()

    async def fail_stale(self, started_before: datetime) -> None:
        """Mark `failed` the User's replies still running from before then."""
        await self.session.execute(
            update(Turn)
            .where(
                Turn.user_id == self.user_id,
                Turn.status == "running",
                Turn.started_at < started_before,
            )
            .values(status="failed")
        )

    async def start_reply(self, turn_id: UUID, reply_to: UUID, agent_id: str) -> bool:
        """Insert a `running` agent Turn; False while another reply runs."""
        started = await self.session.scalar(
            insert(Turn)
            .values(
                id=turn_id,
                user_id=self.user_id,
                author="agent",
                agent_id=agent_id,
                reply_to=reply_to,
                status="running",
            )
            # The one-running-reply and one-live-reply indexes (5.7).
            .on_conflict_do_nothing()
            .returning(Turn.id)
        )
        return started is not None

    async def finish(self, turn_id: UUID, status: TurnStatus, text: str | None) -> None:
        """Write a running reply's status and text, once."""
        await self.session.execute(
            update(Turn)
            .where(
                Turn.id == turn_id,
                Turn.user_id == self.user_id,
                Turn.status == "running",
            )
            .values(status=status, text=text)
        )


class ToolCallRepository(UserRepository[ToolCall]):
    model = ToolCall

    async def for_turns(self, turn_ids: Sequence[UUID]) -> Sequence[ToolCall]:
        """The tool calls of these Turns, in order within each Turn."""
        if not turn_ids:
            return []
        return (
            await self.session.scalars(
                self.select()
                .where(ToolCall.turn_id.in_(turn_ids))
                .order_by(ToolCall.turn_id, ToolCall.position)
            )
        ).all()


def recent(user_id: UUID):
    """The User's live Turns, newest first; callers add the window and limit."""
    return (
        select(Turn)
        .where(Turn.user_id == user_id, Turn.deleted_at.is_(None))
        .order_by(Turn.started_at.desc(), Turn.id.desc())
    )
