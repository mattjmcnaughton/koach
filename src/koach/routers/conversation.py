"""The conversation and Tell Koach (T19, ADR 0004).

`POST /api/conversation/turns` saves the person's Turn and answers with a
server-sent event stream that follows Koach's reply. Every refusal comes
before the stream starts, as an ordinary error. The reply runs in its own
task, so a dropped connection ends only the stream: the reply still finishes
and is saved, and `GET /api/conversation` shows it.

A meal photo comes in the Turn's JSON body as base64. It is re-encoded, which
drops its metadata, EXIF location included, before Koach starts, so a photo
that cannot be read is refused before the stream. It is never logged, stored
or echoed in an error (AGT-6, U19).

Browser only: `CurrentUserDep` refuses any `Authorization` header.
"""

from collections.abc import AsyncIterator
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Query, Response
from fastapi.responses import StreamingResponse
from pydantic import AwareDatetime

from koach.dependencies import CurrentUserDep, Sessions, person_actor
from koach.dtos.offers import OfferOut
from koach.dtos.stream import (
    ConversationOut,
    ConversationPatchIn,
    ConversationPreviewOut,
    ConversationsOut,
    ConversationSummaryOut,
    StoppedOut,
    StreamEventOut,
    ToolCallOut,
    TurnIn,
    TurnOut,
)
from koach.services import conversations, photos
from koach.services.conversation import (
    AGENT_ID,
    SavedReply,
    TurnView,
    chart_of,
    follow,
    question_fields,
    read_conversation,
    skill_ref,
    start_reply,
    stop_reply,
    tool_call_event,
)
from koach.services.profile import get_profile

router = APIRouter(prefix="/api/conversation", tags=["conversation"])
# The list of conversations and each one's own routes (T81, ADR 0017).
conversations_router = APIRouter(prefix="/api/conversations", tags=["conversation"])

_STREAM_HEADERS = {
    "Cache-Control": "no-store",
    # Proxies must pass each event on at once.
    "X-Accel-Buffering": "no",
}


class EventStreamResponse(StreamingResponse):
    media_type = "text/event-stream"


def _turn(view: TurnView) -> TurnOut:
    turn = view.turn
    return TurnOut(
        id=turn.id,
        author=turn.author,
        agent_id=turn.agent_id,
        agent_name=view.agent_name,
        reply_to=turn.reply_to,
        text=turn.text,
        photo_count=turn.photo_count,
        status=view.status,
        started_at=turn.started_at,
        tool_calls=[
            ToolCallOut(
                position=c.position,
                tool=c.tool,
                status=c.status,
                entry_id=c.entry_id,
                skill_id=skill_ref(c),
                offer_id=c.offer_id,
                chart=chart_of(c),
                **question_fields(c),
            )
            for c in view.tool_calls
        ],
        offer=None if view.offer is None else OfferOut.of(view.offer),
        kind=turn.kind,
    )


def _summary(summary: conversations.Summary) -> ConversationSummaryOut:
    c = summary.conversation
    p = summary.preview
    return ConversationSummaryOut(
        id=c.id,
        title=c.title,
        started_by=c.started_by,
        agent_name=summary.agent_name,
        created_at=c.created_at,
        updated_at=c.updated_at,
        last_turn_at=c.last_turn_at,
        archived=c.archived_at is not None,
        preview=None
        if p is None
        else ConversationPreviewOut(
            author=p.author,
            agent_id=p.agent_id,
            agent_name=None
            if p.author == "person"
            else "Koach"
            if p.agent_id == AGENT_ID
            else summary.agent_name,
            text=p.text,
            photo_count=p.photo_count,
        ),
        open_offers=summary.open_offers,
        open_offer_turn_id=summary.open_offer_turn_id,
        open_offer_at=summary.open_offer_at,
        unread=summary.unread,
    )


@conversations_router.get("")
async def list_conversations(
    user: CurrentUserDep,
    sessions: Sessions,
    response: Response,
    open_offers: bool = False,
    before: AwareDatetime | None = None,
    limit: int = Query(30, ge=1, le=100),
) -> ConversationsOut:
    """Conversations newest first, or only those holding open offers.

    Archived ones are left out. `resume` is what Tell Koach opens: one with a
    reply running, else the newest the person started if its last message is
    under 2 hours old, else none (a new chat, made by its first message).
    """
    response.headers["Cache-Control"] = "no-store"
    listing = await conversations.list_conversations(
        sessions,
        person_actor(user),
        open_offers_only=open_offers,
        before=before,
        limit=limit,
    )
    return ConversationsOut(
        conversations=[_summary(s) for s in listing.summaries],
        resume=listing.resume,
        open_offers=listing.open_offers,
    )


@conversations_router.get("/{conversation_id}")
async def get_conversation(
    conversation_id: UUID,
    user: CurrentUserDep,
    sessions: Sessions,
    response: Response,
    before: AwareDatetime | None = None,
    limit: int = Query(50, ge=1, le=100),
) -> ConversationOut:
    """One conversation's latest Turns, oldest first, or those before `before`."""
    response.headers["Cache-Control"] = "no-store"
    views = await read_conversation(
        sessions, person_actor(user), conversation_id, before=before, limit=limit
    )
    profile = await get_profile(sessions, user.user_id)
    async with sessions() as session:
        found = await conversations.get_conversation(
            session, user.user_id, conversation_id
        )
    return ConversationOut(
        id=found.id,
        title=found.title,
        started_by=found.started_by,
        archived=found.archived_at is not None,
        turns=[_turn(v) for v in views],
        # An outside agent's conversation shows the mode its writes run under
        # (T80, ADR 0020).
        agent_mode=profile.external_agent_mode
        if found.started_by == "external_agent"
        else profile.agent_mode,
    )


@conversations_router.patch("/{conversation_id}")
async def update_conversation(
    conversation_id: UUID,
    body: ConversationPatchIn,
    user: CurrentUserDep,
    sessions: Sessions,
) -> ConversationSummaryOut:
    """Rename, archive or unarchive, or mark seen. Archiving deletes nothing."""
    await conversations.update_conversation(
        sessions,
        person_actor(user),
        conversation_id,
        title=body.title,
        archived=body.archived,
        seen=body.seen,
    )
    listing = await conversations.list_conversations(
        sessions, person_actor(user), only=conversation_id
    )
    return _summary(listing.summaries[0])


def _sse(event: dict[str, Any] | None) -> str:
    """One event, checked against the published schema, or a heartbeat."""
    if event is None:
        return ": heartbeat\n\n"
    checked = StreamEventOut.model_validate(event)
    return f"event: {checked.root.type}\ndata: {checked.model_dump_json()}\n\n"


def _started(person_turn_id: UUID, agent_turn_id: UUID) -> str:
    return _sse(
        {
            "type": "started",
            "person_turn_id": str(person_turn_id),
            "agent_turn_id": str(agent_turn_id),
        }
    )


async def _saved_stream(saved: SavedReply) -> AsyncIterator[str]:
    turn = saved.agent.turn
    yield _started(saved.person_turn_id, turn.id)
    for call in saved.agent.tool_calls:
        yield _sse(tool_call_event(call))
    offer = saved.agent.offer
    yield _sse(
        {
            "type": "done",
            "turn_id": str(turn.id),
            "text": turn.text or "",
            "offer_id": str(offer.offer.id) if offer else None,
        }
    )


@router.post(
    "/turns",
    response_class=EventStreamResponse,
    responses={
        200: {
            "description": "Server-sent events: `started`, then `tool_call`, "
            "`offer` and `text`, then one `done` or `error`. Comments are "
            "heartbeats.",
            "model": StreamEventOut,
        }
    },
)
async def send_turn(
    body: TurnIn, user: CurrentUserDep, sessions: Sessions
) -> EventStreamResponse:
    """Tell Koach: save the person's Turn and stream Koach's reply.

    Resending a Turn's ID returns its `done` reply without running Koach
    again, is 409 `reply_running` while it runs, and after a failed reply
    starts a new one. A second Turn while a reply runs is 409 `reply_running`.
    """
    prepared = [await photos.prepare(photo) for photo in body.photos]
    started = await start_reply(
        sessions,
        person_actor(user),
        body.id,
        body.text,
        prepared,
        body.starter,
        body.conversation_id,
    )
    if isinstance(started, SavedReply):
        return EventStreamResponse(_saved_stream(started), headers=_STREAM_HEADERS)

    async def stream() -> AsyncIterator[str]:
        yield _started(started.person_turn_id, started.agent_turn_id)
        async for event in follow(started.reply):
            yield _sse(event)

    return EventStreamResponse(stream(), headers=_STREAM_HEADERS)


@router.post("/turns/{agent_turn_id}/stop")
async def stop_turn(
    agent_turn_id: UUID, user: CurrentUserDep, sessions: Sessions
) -> StoppedOut:
    """Stop Koach's reply: the words so far are saved as the reply.

    A reply that already ended, or runs elsewhere, is left alone: `stopped`
    is false.
    """
    return StoppedOut(stopped=await stop_reply(person_actor(user), agent_turn_id))
