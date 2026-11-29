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
    StreamEventOut,
    ToolCallOut,
    TurnIn,
    TurnOut,
)
from koach.services import photos
from koach.services.conversation import (
    SavedReply,
    TurnView,
    follow,
    question_fields,
    read_conversation,
    skill_ref,
    start_reply,
    tool_call_event,
)
from koach.services.profile import get_profile

router = APIRouter(prefix="/api/conversation", tags=["conversation"])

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
        photo_sent=turn.photo_sent,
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
                **question_fields(c),
            )
            for c in view.tool_calls
        ],
        offer=None if view.offer is None else OfferOut.of(view.offer),
        kind=turn.kind,
    )


@router.get("")
async def get_conversation(
    user: CurrentUserDep,
    sessions: Sessions,
    response: Response,
    before: AwareDatetime | None = None,
    limit: int = Query(50, ge=1, le=100),
) -> ConversationOut:
    """The latest Turns, oldest first, or those before `before`, and the agent mode."""
    response.headers["Cache-Control"] = "no-store"
    views = await read_conversation(
        sessions, person_actor(user), before=before, limit=limit
    )
    profile = await get_profile(sessions, user.user_id)
    return ConversationOut(
        turns=[_turn(v) for v in views], agent_mode=profile.agent_mode
    )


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
    photo = None if body.photo is None else await photos.prepare(body.photo)
    started = await start_reply(
        sessions, person_actor(user), body.id, body.text, photo, body.starter
    )
    if isinstance(started, SavedReply):
        return EventStreamResponse(_saved_stream(started), headers=_STREAM_HEADERS)

    async def stream() -> AsyncIterator[str]:
        yield _started(started.person_turn_id, started.agent_turn_id)
        async for event in follow(started.reply):
            yield _sse(event)

    return EventStreamResponse(stream(), headers=_STREAM_HEADERS)
