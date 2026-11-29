"""Training maxes (T47, TRN-7a): the person's, from the browser.

Agents reach the same services through the tool catalog
(services/tools/training_maxes.py), and set one only at the person's request,
with the number they state. The load goes in with its unit and comes out in kg
(D9).
"""

from datetime import date
from uuid import UUID

from fastapi import APIRouter, Response, status

from koach.dependencies import CurrentUserDep, Sessions
from koach.dtos.training_maxes import TrainingMaxesOut, TrainingMaxIn, TrainingMaxOut
from koach.middleware import request_id
from koach.services import training_maxes
from koach.services.auth import CurrentUser
from koach.services.training import kilograms
from koach.services.unit_of_work import Actor

router = APIRouter(prefix="/api", tags=["training"])


def _person(user: CurrentUser) -> Actor:
    return Actor(
        user_id=user.user_id,
        source="person",
        interface="web",
        request_id=request_id.get(),
    )


@router.get("/exercises/{exercise_id}/training-maxes")
async def read_training_maxes(
    exercise_id: UUID, user: CurrentUserDep, sessions: Sessions, response: Response
) -> TrainingMaxesOut:
    """The exercise's training maxes, by date; each applies until a later one."""
    response.headers["Cache-Control"] = "no-store"
    found = await training_maxes.list_training_maxes(
        sessions, user.user_id, exercise_id
    )
    return TrainingMaxesOut(
        exercise_id=exercise_id,
        training_maxes=[
            TrainingMaxOut.model_validate(t, from_attributes=True) for t in found
        ],
    )


@router.put("/exercises/{exercise_id}/training-maxes/{effective_from}")
async def set_training_max(
    exercise_id: UUID,
    effective_from: date,
    body: TrainingMaxIn,
    user: CurrentUserDep,
    sessions: Sessions,
) -> TrainingMaxOut:
    """Set the training max from a date; again replaces that date's."""
    written = await training_maxes.set_training_max(
        sessions,
        _person(user),
        exercise_id,
        effective_from,
        kilograms(body.load.value, body.load.unit),
    )
    return TrainingMaxOut.model_validate(written, from_attributes=True)


@router.delete(
    "/exercises/{exercise_id}/training-maxes/{effective_from}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def clear_training_max(
    exercise_id: UUID, effective_from: date, user: CurrentUserDep, sessions: Sessions
) -> None:
    """Remove the date's training max; again changes nothing."""
    await training_maxes.clear_training_max(
        sessions, _person(user), exercise_id, effective_from
    )
