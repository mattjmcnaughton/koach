"""Conversations: the list, and which conversation each Turn goes in (T81, ADR 0017).

Core refactor plan 1.5 and 4.2.

- **The person's.** Tell Koach sends into the conversation the client names,
  creating it with the first message, titled from its words, so empty chats
  never pile up. With none named, it follows the 2-hour rule: the newest
  conversation the person started, if its last Turn is under 2 hours old,
  else a new one (`domain.conversations`).
- **An external agent's** is one conversation per agent, named after its key
  or connection; its one-per-agent index makes it once when first calls race.
  Its hourly Turns and its offer Turns go there; only that agent writes in
  it, so the person's Turns are refused there.
- **A suggestion run's** is its own conversation, made once by its index, titled
  with what it suggests once it has offered. The person may reply there.
- **The list** reads each row's preview, open offers and unread dot on
  request; none is stored. A conversation with no Turn to show is not listed.
  Archiving hides one from the list and deletes nothing.

The person's only (`PERSON_ONLY`): conversations are the conversation's own
routes (constitution 4.1).
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

from sqlalchemy import Select, and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from koach.domain.conversations import STALE_AFTER, resumes, title_from
from koach.errors import AppError, NotFoundError
from koach.models.conversation import Conversation, Turn
from koach.models.offers import Offer
from koach.repositories.conversation import ConversationRepository, shown
from koach.services.api_keys import agent_names
from koach.services.profile import require_person_in_browser
from koach.services.unit_of_work import Actor, unit_of_work


class ConversationReadOnlyError(AppError):
    status_code = 409
    code = "conversation_read_only"

    def __init__(self) -> None:
        super().__init__(
            "Only that agent writes in its conversation. Start a new chat to "
            "tell Koach."
        )


async def for_agent(session: AsyncSession, actor: Actor) -> UUID:
    """The external agent's conversation, made by its first Turn."""
    assert actor.agent_id is not None
    names = await agent_names(session, actor.user_id, {actor.agent_id})
    conversation = await ConversationRepository(session, actor.user_id).ensure(
        # A random ID: one derived from the agent's could be taken first by
        # another User's chat, leaving this agent no conversation.
        uuid.uuid4(),
        title=names.get(actor.agent_id, "Outside agent")[:120],
        started_by="external_agent",
        agent_id=actor.agent_id,
    )
    return conversation.id


async def for_suggestion_run(
    session: AsyncSession, user_id: UUID, run_id: UUID, title: str
) -> UUID:
    """The suggestion run's own conversation, made as its Turn starts."""
    conversation = await ConversationRepository(session, user_id).ensure(
        uuid.uuid4(),
        title=title,
        started_by="suggestion_run",
        suggestion_run_id=run_id,
    )
    return conversation.id


async def for_person_turn(
    session: AsyncSession,
    user_id: UUID,
    conversation_id: UUID | None,
    text: str | None,
    photo_count: int,
    now: datetime,
) -> UUID:
    """The conversation the person's Turn goes in, created with its first message.

    Refused in an external agent's conversation. With none named, the 2-hour
    rule picks one.
    """
    conversations = ConversationRepository(session, user_id)
    if conversation_id is None:
        newest = await conversations.newest_started_by_person()
        if newest is not None and resumes(newest.last_turn_at, now):
            return newest.id
        conversation_id = uuid.uuid4()
    existing = await conversations.get(conversation_id)
    if existing is not None:
        if existing.started_by == "external_agent":
            raise ConversationReadOnlyError()
        return existing.id
    created = await conversations.ensure(
        conversation_id, title=title_from(text, photo_count), started_by="person"
    )
    return created.id


async def name_after_offer(
    session: AsyncSession, user_id: UUID, turn_id: UUID, title: str | None
) -> None:
    """Title a suggestion run's conversation with what its offer suggests."""
    if not title:
        return
    conversation_id = await session.scalar(
        select(Turn.conversation_id).where(Turn.id == turn_id, Turn.user_id == user_id)
    )
    if conversation_id is not None:
        await ConversationRepository(session, user_id).update(
            conversation_id, title=title
        )


# --- the list -----------------------------------------------------------------


@dataclass(frozen=True)
class Preview:
    author: Literal["person", "agent"]
    agent_id: str | None
    text: str | None
    photo_count: int


@dataclass(frozen=True)
class Summary:
    conversation: Conversation
    # The external agent's name, for a conversation an agent started.
    agent_name: str | None
    preview: Preview | None
    open_offers: int
    # The newest open offer's Turn, to open the conversation at it.
    open_offer_turn_id: UUID | None
    open_offer_at: datetime | None
    # Something was added since the person last opened it.
    unread: bool


@dataclass(frozen=True)
class Listing:
    summaries: list[Summary]
    # What Tell Koach opens: a conversation with a reply running, else the
    # newest the person started while under 2 hours old; None for a new one.
    resume: UUID | None
    # Open offers across every conversation.
    open_offers: int


def _listed(
    user_id: UUID, only: UUID | None, open_offers_only: bool
) -> Select[tuple[Conversation]]:
    live = select(Conversation).where(
        Conversation.user_id == user_id, Conversation.deleted_at.is_(None)
    )
    if only is not None:
        # One row, archived or not, as a rename or an archive returns it.
        return live.where(Conversation.id == only)
    has_shown = shown(user_id).where(Turn.conversation_id == Conversation.id).exists()
    if open_offers_only:
        # An open offer still waits for an answer, so archiving never hides it:
        # the filter lists every offer its count counts.
        return live.where(has_shown)
    return live.where(Conversation.archived_at.is_(None), has_shown)


def _open_offers(user_id: UUID):
    return (
        select(Turn.conversation_id, Offer.turn_id, Offer.created_at)
        .join(Offer, and_(Offer.turn_id == Turn.id, Offer.user_id == user_id))
        .where(
            Turn.user_id == user_id,
            Turn.deleted_at.is_(None),
            Offer.status == "open",
            Offer.deleted_at.is_(None),
        )
        .order_by(Offer.created_at.desc())
    )


async def _previews(
    session: AsyncSession, user_id: UUID, ids: Sequence[UUID]
) -> dict[UUID, Preview]:
    """Each conversation's newest Turn with words or photos."""
    if not ids:
        return {}
    newest = (
        shown(user_id)
        .where(
            Turn.conversation_id.in_(ids),
            or_(Turn.text.is_not(None), Turn.photo_count > 0),
        )
        .order_by(None)
        .order_by(Turn.conversation_id, Turn.started_at.desc(), Turn.id.desc())
        .distinct(Turn.conversation_id)
    )
    return {
        t.conversation_id: Preview(t.author, t.agent_id, t.text, t.photo_count)
        for t in (await session.scalars(newest)).all()
    }


async def _unprompted(
    session: AsyncSession, user_id: UUID, ids: Sequence[UUID]
) -> dict[UUID, datetime]:
    """Each conversation's newest Turn an agent or a run added unasked.

    A reply to the person's own message is not news to them, so it never
    brings back the unread dot.
    """
    if not ids:
        return {}
    rows = await session.execute(
        select(Turn.conversation_id, func.max(Turn.started_at))
        .where(
            Turn.user_id == user_id,
            Turn.deleted_at.is_(None),
            Turn.conversation_id.in_(ids),
            Turn.author == "agent",
            Turn.reply_to.is_(None),
        )
        .group_by(Turn.conversation_id)
    )
    return {conversation_id: at for conversation_id, at in rows.tuples()}


async def _resume(session: AsyncSession, user_id: UUID, now: datetime) -> UUID | None:
    running = await session.scalar(
        select(Turn.conversation_id).where(
            Turn.user_id == user_id,
            Turn.deleted_at.is_(None),
            Turn.status == "running",
            Turn.started_at >= now - STALE_AFTER,
        )
    )
    if running is not None:
        return running
    newest = await ConversationRepository(session, user_id).newest_started_by_person()
    if newest is not None and resumes(newest.last_turn_at, now):
        return newest.id
    return None


async def list_conversations(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    *,
    open_offers_only: bool = False,
    before: datetime | None = None,
    limit: int = 30,
    only: UUID | None = None,
) -> Listing:
    """Conversations newest first by last Turn, or only those with open offers.

    `only` reads one conversation's row, archived or not.
    """
    require_person_in_browser(actor)
    user_id = actor.user_id
    now = datetime.now(UTC)
    async with sessions() as session:
        offered = (await session.execute(_open_offers(user_id))).tuples().all()
        by_conversation: dict[UUID, list[tuple[UUID, datetime]]] = {}
        for conversation_id, turn_id, created_at in offered:
            by_conversation.setdefault(conversation_id, []).append(
                (turn_id, created_at)
            )
        when = func.coalesce(Conversation.last_turn_at, Conversation.created_at)
        query = (
            _listed(user_id, only, open_offers_only)
            .order_by(when.desc(), Conversation.id)
            .limit(limit)
        )
        if open_offers_only:
            query = query.where(Conversation.id.in_(list(by_conversation)))
        if before is not None:
            query = query.where(when < before)
        found = (await session.scalars(query)).all()
        ids = [c.id for c in found]
        previews = await _previews(session, user_id, ids)
        unprompted = await _unprompted(session, user_id, ids)
        names = await agent_names(
            session,
            user_id,
            {c.agent_id for c in found if c.agent_id}
            | {p.agent_id for p in previews.values() if p.agent_id},
        )
        summaries = []
        for c in found:
            offers = by_conversation.get(c.id, [])
            newest_offer = offers[0] if offers else None
            summaries.append(
                Summary(
                    conversation=c,
                    agent_name=names.get(c.agent_id) if c.agent_id else None,
                    preview=previews.get(c.id),
                    open_offers=len(offers),
                    open_offer_turn_id=newest_offer[0] if newest_offer else None,
                    open_offer_at=newest_offer[1] if newest_offer else None,
                    unread=c.started_by != "person"
                    and c.id in unprompted
                    and (c.seen_at is None or c.seen_at < unprompted[c.id]),
                )
            )
        return Listing(
            summaries=summaries,
            resume=await _resume(session, user_id, now),
            open_offers=len(offered),
        )


async def get_conversation(
    session: AsyncSession, user_id: UUID, conversation_id: UUID
) -> Conversation:
    found = await ConversationRepository(session, user_id).get(conversation_id)
    if found is None:
        raise NotFoundError()
    return found


async def update_conversation(
    sessions: async_sessionmaker[AsyncSession],
    actor: Actor,
    conversation_id: UUID,
    *,
    title: str | None = None,
    archived: bool | None = None,
    seen: bool = False,
) -> Conversation:
    """Rename, archive or unarchive, or mark seen; repeating sets the same."""
    require_person_in_browser(actor)
    async with unit_of_work(actor, sessions) as session:
        conversation = await get_conversation(session, actor.user_id, conversation_id)
        now = datetime.now(UTC)
        if title is not None and title != conversation.title:
            conversation.title = title
            conversation.updated_at = now
        if archived is not None and archived != (conversation.archived_at is not None):
            conversation.archived_at = now if archived else None
        if seen:
            conversation.seen_at = now
        await session.flush()
        return conversation
