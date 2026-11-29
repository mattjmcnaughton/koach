"""Offers (T40, TDD R2 6.4 and 6.5, ADR 0009).

The person reads offers, applies them and says Not now, in the browser:
applying and declining are `PERSON_ONLY`, and their services refuse every
agent actor in every mode (constitution 2.2, AGT-22). Agents read offers with
`read_offers` and `read_offer`, and offer with `offer_changes`, whose
operation is `POST /api/offers`: `AGENT_ONLY`, so here, where only the
person reaches, it is always refused.
"""

from uuid import UUID

from fastapi import APIRouter, Query, Response

from koach.dependencies import CurrentUserDep, Sessions, person_actor
from koach.dtos.offers import AppliedOut, ListedStatus, OfferIn, OfferOut, OffersOut
from koach.services import offers, suggestion_runs
from koach.services.tools import CATALOG

router = APIRouter(prefix="/api/offers", tags=["offers"])


@router.get("")
async def list_offers(
    user: CurrentUserDep,
    sessions: Sessions,
    response: Response,
    status: ListedStatus | None = None,
    limit: int = Query(20, ge=1, le=50),
) -> OffersOut:
    """Offers newest first, with their lines; `status=open&limit=1` for Today's line."""
    response.headers["Cache-Control"] = "no-store"
    found = await offers.list_offers(sessions, user.user_id, status, limit)
    return OffersOut(offers=[OfferOut.of(v) for v in found])


@router.get("/{offer_id}")
async def read_offer(
    offer_id: UUID, user: CurrentUserDep, sessions: Sessions, response: Response
) -> OfferOut:
    """One offer, with its lines, counts and status."""
    response.headers["Cache-Control"] = "no-store"
    return OfferOut.of(await offers.get_offer(sessions, user.user_id, offer_id))


@router.post("")
async def offer_changes(body: OfferIn, user: CurrentUserDep) -> OfferOut:
    """Agents only (`offer_changes`): the person makes a change directly instead.

    Always 403 `agents_only` here.
    """
    raise offers.AgentsOnlyError()


@router.post("/{offer_id}/apply")
async def apply_offer(
    offer_id: UUID, user: CurrentUserDep, sessions: Sessions
) -> AppliedOut:
    """Apply an open offer whole, or not at all; applying again returns it.

    A declined or refused offer is 409 `offer_closed`. A refused write marks the
    offer refused with that line, and nothing changes.
    """
    applied = await offers.apply_offer(sessions, person_actor(user), offer_id, CATALOG)
    # An applied session may be followed by a suggestion (TDD R2 7).
    suggestion_runs.kick(sessions, user.user_id)
    return AppliedOut.of(applied)


@router.post("/{offer_id}/decline")
async def decline_offer(
    offer_id: UUID, user: CurrentUserDep, sessions: Sessions
) -> OfferOut:
    """Not now: nothing changes but the offer. An applied or refused one is 409."""
    return OfferOut.of(
        await offers.decline_offer(sessions, person_actor(user), offer_id)
    )
