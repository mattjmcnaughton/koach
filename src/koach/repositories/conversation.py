"""The User's Turns and tool calls (TDD 5.7)."""

from collections.abc import Sequence
from datetime import datetime
from uuid import UUID

from sqlalchemy import or_, select, update
from sqlalchemy.dialects.postgresql import insert

from koach.models.conversation import (
    Conversation,
    StartedBy,
    ToolCall,
    Turn,
    TurnKind,
    TurnStatus,
)
from koach.repositories.base import ConflictError, UserRepository


class ConversationRepository(UserRepository[Conversation]):
    model = Conversation

    async def ensure(
        self,
        conversation_id: UUID,
        *,
        title: str,
        started_by: StartedBy,
        agent_id: str | None = None,
        suggestion_run_id: UUID | None = None,
    ) -> Conversation:
        """Create the conversation unless it exists; returns it either way.

        Repeat-safe by ID, and an agent's or a run's by the one-per-agent and
        one-per-run indexes: two first calls at once create it once
        (constitution 3.4). An ID that is another User's, or already another
        kind of conversation, is `ConflictError`.
        """
        await self.session.execute(
            insert(Conversation)
            .values(
                id=conversation_id,
                user_id=self.user_id,
                title=title,
                started_by=started_by,
                agent_id=agent_id,
                suggestion_run_id=suggestion_run_id,
            )
            .on_conflict_do_nothing()
        )
        # An agent's or a run's is found by its key: the backfill and the
        # pre-T81 trigger made agents' with IDs of their own.
        key = (
            Conversation.agent_id == agent_id
            if started_by == "external_agent"
            else Conversation.suggestion_run_id == suggestion_run_id
            if started_by == "suggestion_run"
            else Conversation.id == conversation_id
        )
        found = await self.session.scalar(
            select(Conversation)
            .where(
                key,
                Conversation.started_by == started_by,
                Conversation.user_id == self.user_id,
                Conversation.deleted_at.is_(None),
            )
            .execution_options(populate_existing=True)
        )
        if found is None or found.started_by != started_by:
            raise ConflictError(f"{conversation_id} is another conversation")
        return found

    async def newest_started_by_person(self) -> Conversation | None:
        """The newest live conversation the person started: what Tell Koach resumes."""
        return await self.session.scalar(
            self.select()
            .where(
                Conversation.started_by == "person",
                Conversation.archived_at.is_(None),
                Conversation.last_turn_at.is_not(None),
            )
            .order_by(Conversation.last_turn_at.desc())
            .limit(1)
        )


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

    async def start_reply(
        self, turn_id: UUID, reply_to: UUID, agent_id: str, conversation_id: UUID
    ) -> bool:
        """Insert a `running` agent Turn; False while another reply runs."""
        started = await self.session.scalar(
            insert(Turn)
            .values(
                id=turn_id,
                user_id=self.user_id,
                conversation_id=conversation_id,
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

    async def start_suggestion(
        self, turn_id: UUID, agent_id: str, conversation_id: UUID
    ) -> bool:
        """Insert a `running` suggestion Turn; False while a reply runs (TDD R2 7)."""
        started = await self.session.scalar(
            insert(Turn)
            .values(
                id=turn_id,
                user_id=self.user_id,
                conversation_id=conversation_id,
                author="agent",
                agent_id=agent_id,
                reply_to=None,
                kind="suggestion",
                status="running",
            )
            # The one-running-reply index: a suggestion never runs beside one.
            .on_conflict_do_nothing()
            .returning(Turn.id)
        )
        return started is not None

    async def hide(self, turn_id: UUID) -> None:
        """Hide a suggestion Turn that offered nothing (PRD 11)."""
        await self.session.execute(
            update(Turn)
            .where(
                Turn.id == turn_id,
                Turn.user_id == self.user_id,
                Turn.kind == "suggestion",
            )
            .values(hidden=True)
        )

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


async def turn_kind(session, user_id: UUID, turn_id: UUID) -> TurnKind | None:
    """A Turn's kind: `suggestion` for one the server started (TDD R2 7)."""
    return await session.scalar(
        select(Turn.kind).where(Turn.id == turn_id, Turn.user_id == user_id)
    )


def recent(user_id: UUID):
    """The User's live, shown Turns, newest first; callers add window and limit.

    A hidden suggestion Turn is left out of the conversation and of what the
    model sees again; its tool calls stay stored (TDD R2 7).
    """
    return (
        select(Turn)
        .where(
            Turn.user_id == user_id,
            Turn.deleted_at.is_(None),
            Turn.hidden.is_(False),
        )
        .order_by(Turn.started_at.desc(), Turn.id.desc())
    )


def shown(user_id: UUID):
    """The User's Turns a conversation shows, newest first.

    Live and not hidden (`recent`). An external agent's hour whose only calls
    offered is empty: each offer sits on a Turn of its own (R3 TDD 6.1), so it
    is left out.
    """
    has_calls = (
        select(ToolCall.id)
        .where(
            ToolCall.user_id == user_id,
            ToolCall.turn_id == Turn.id,
            ToolCall.deleted_at.is_(None),
        )
        .exists()
    )
    return recent(user_id).where(
        or_(
            Turn.author == "person",
            Turn.agent_id == "koach",
            Turn.text.is_not(None),
            has_calls,
        )
    )
