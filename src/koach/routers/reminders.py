"""Reminders (T79): the two times, and this browser's push subscription.

Browser only: `CurrentUserDep` refuses any `Authorization` header and the
service refuses any actor but the person on the web. A device belongs to the
browser that allowed notifications, and the times are the person's, so every
route here is on `PERSON_ONLY` (ADR 0008).
"""

from uuid import UUID

from fastapi import APIRouter, Request, Response

from koach.dependencies import CurrentUserDep, Sessions, person_actor
from koach.dtos.reminders import PushDeviceIn, PushDeviceOut, RemindersIn, RemindersOut
from koach.services import reminders

router = APIRouter(prefix="/api", tags=["reminders"])


def _out(found: reminders.ReminderSettings) -> RemindersOut:
    return RemindersOut(
        workout_at=found.workout_at,
        logging_at=found.logging_at,
        vapid_public_key=found.vapid_public_key,
    )


@router.get("/reminders")
async def read_reminders(
    user: CurrentUserDep, sessions: Sessions, response: Response
) -> RemindersOut:
    """The workout and logging reminder times (null is off), and the key a
    browser subscribes with (null when this server sends no push)."""
    response.headers["Cache-Control"] = "no-store"
    return _out(await reminders.read_settings(sessions, person_actor(user)))


@router.put("/reminders")
async def set_reminders(
    body: RemindersIn, user: CurrentUserDep, sessions: Sessions
) -> RemindersOut:
    """Set both reminder times, local in the profile's time zone; null is off.

    Each reminder is sent at most once a day, from its time to 2 hours after,
    and only when something is missing: a workout on today's plan not done, or
    no food or a daily habit not recorded. Never on an off day.
    """
    return _out(
        await reminders.set_times(
            sessions,
            person_actor(user),
            workout_at=body.workout_at,
            logging_at=body.logging_at,
        )
    )


@router.post("/push-devices")
async def register_push_device(
    body: PushDeviceIn, request: Request, user: CurrentUserDep, sessions: Sessions
) -> PushDeviceOut:
    """Keep this browser's push subscription; repeating it refreshes its keys.

    The endpoint must be HTTPS on Apple's, Google's, Mozilla's or Microsoft's
    push service (`422 push_endpoint_not_allowed`).
    """
    device_id = await reminders.register_device(
        sessions,
        person_actor(user),
        endpoint=body.endpoint,
        p256dh=body.keys.p256dh,
        auth=body.keys.auth,
        user_agent=request.headers.get("user-agent"),
    )
    return PushDeviceOut(id=device_id)


@router.delete("/push-devices/{device_id}", status_code=204)
async def remove_push_device(
    device_id: UUID, user: CurrentUserDep, sessions: Sessions
) -> None:
    """Stop sending to a device. One already gone changes nothing."""
    await reminders.remove_device(sessions, person_actor(user), device_id)
