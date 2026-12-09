"""Reminders over Web Push (T79, plan 4.4's proof).

A fake push service and a fixed clock: at 18:00 with Upper A unrecorded
exactly one push goes; with it recorded, none; two ticks or two machines still
send one; a 410 removes the device; a day with everything logged sends no
logging reminder; an off day sends no workout reminder; a workout in progress
isn't done. Signs in through the real Keycloak and runs as koach_app with its
production grants. All data is synthetic.
"""

import asyncio
from datetime import datetime
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest

from koach.domain.reminders import PushMessage
from koach.models.reminders import PushDevice
from koach.services import reminders
from koach.services.push import PushResult
from tests.integration import test_auth
from tests.integration.test_seasons import _goal, _habit, _season
from tests.integration.test_training import _signed_in

_scalar = test_auth._scalar
_sign_in_settings = test_auth._sign_in_settings
app = test_auth.app
browsers = test_auth.browsers
sessions = test_auth.sessions

pytestmark = pytest.mark.anyio

NY = ZoneInfo("America/New_York")
MONDAY = "2026-11-30"
# A subscription's keys: RFC 8291 Appendix A's receiver.
KEYS = {
    "p256dh": "BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcx"
    "aOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4",
    "auth": "BTBZMqHH6r4Tts7J_aSIgg",
}


class RecordingPushSender:
    """A fake push service: it keeps what it was sent, and calls nothing."""

    public_key = KEYS["p256dh"]

    def __init__(self, result: PushResult = PushResult.DELIVERED) -> None:
        self.result = result
        self.pushes: list[dict] = []

    async def send(self, device: PushDevice, message: PushMessage) -> PushResult:
        self.pushes.append(
            {"user_id": str(device.user_id), **message.payload("https://koach.test")}
        )
        return self.result


async def _send_due(sessions, sender, now: datetime):
    """One tick as a fresh process would run it: the schedule read anew."""
    schedule = await reminders.load_schedule(sessions)
    return await reminders.send_due(sessions, sender, now, schedule, set())


def _at(day: str, hour: int, minute: int = 0) -> datetime:
    return datetime.fromisoformat(day).replace(hour=hour, minute=minute, tzinfo=NY)


async def _ok(response) -> dict:
    assert response.status_code == 200, response.text
    return response.json()


async def _reminders_on(browser, *, workout_at="18:00", logging_at=None) -> str:
    """Set the times and register one iPhone; the device's ID."""
    await _ok(
        await browser.koach.put(
            "/api/reminders", json={"workout_at": workout_at, "logging_at": logging_at}
        )
    )
    device = await _ok(
        await browser.koach.post(
            "/api/push-devices",
            json={
                "endpoint": f"https://web.push.apple.com/{uuid4()}",
                "keys": KEYS,
            },
        )
    )
    return device["id"]


async def _plan(browser, name: str, day: str = MONDAY) -> dict:
    return await _ok(
        await browser.koach.post(
            "/api/planned-workouts",
            json={
                "id": str(uuid4()),
                "local_date": day,
                "name": name,
                "activity_type": "strength",
            },
        )
    )


async def _outcome(owner_engine, user_id, kind: str, day: str):
    return await _scalar(
        owner_engine,
        "SELECT outcome FROM reminder_sends"
        " WHERE user_id = :u AND kind = :k AND local_date = :d",
        u=user_id,
        k=kind,
        d=datetime.fromisoformat(day).date(),
    )


async def test_one_push_at_six_for_an_unrecorded_workout_and_none_once_done(
    browsers, sessions, owner_engine
):
    ada, user_id = await _signed_in(browsers)
    await _reminders_on(ada)
    await _plan(ada, "Upper A")
    sender = RecordingPushSender()

    # Before its time, nothing.
    assert await _send_due(sessions, sender, _at(MONDAY, 17, 55)) == {}
    sent = await _send_due(sessions, sender, _at(MONDAY, 18, 0))
    assert sent == {"delivered": 1}
    (push,) = sender.pushes
    assert push["user_id"] == str(user_id)
    assert push["notification"]["body"] == "Upper A is still on today's plan."
    assert push["notification"]["navigate"].endswith("/today")
    assert await _outcome(owner_engine, user_id, "workout", MONDAY) == "delivered"
    # The next tick finds it claimed.
    again = await _send_due(sessions, sender, _at(MONDAY, 18, 5))
    assert again == {"already_claimed": 1}
    assert len(sender.pushes) == 1

    # Tuesday's is recorded before its time: nothing is sent.
    tuesday = await _plan(ada, "Lower A", "2026-12-01")
    await _ok(
        await ada.koach.put(
            f"/api/plan-items/{tuesday['id']}/outcome", json={"outcome": "skipped"}
        )
    )
    quiet = await _send_due(sessions, sender, _at("2026-12-01", 18, 0))
    assert quiet == {"nothing_due": 1}
    assert len(sender.pushes) == 1
    assert await _outcome(owner_engine, user_id, "workout", "2026-12-01") == (
        "nothing_due"
    )
    # More than 2 hours late, Wednesday's is dropped, not sent late.
    await _plan(ada, "Upper B", "2026-12-02")
    late = await _send_due(sessions, sender, _at("2026-12-02", 20, 0))
    assert late == {}


async def test_two_machines_ticking_at_once_send_one(browsers, sessions):
    ada, _ = await _signed_in(browsers)
    await _reminders_on(ada)
    await _plan(ada, "Upper A")
    sender = RecordingPushSender()
    counts = await asyncio.gather(
        *(_send_due(sessions, sender, _at(MONDAY, 18, 1)) for _ in range(4))
    )
    assert sum((c for c in counts), start=type(counts[0])()) == {
        "delivered": 1,
        "already_claimed": 3,
    }
    assert len(sender.pushes) == 1


async def test_a_workout_in_progress_isnt_done_and_an_off_day_sends_nothing(
    browsers, sessions, owner_engine
):
    ada, user_id = await _signed_in(browsers)
    await _reminders_on(ada)
    plan = await _plan(ada, "Lower A")
    entry_id = str(uuid4())
    await _ok(
        await ada.koach.post(
            f"/api/planned-workouts/{plan['id']}/start",
            json={"id": entry_id, "local_date": MONDAY},
        )
    )
    # A note written mid-workout stays out of the push: a lock screen shows it.
    exercises = await _ok(await ada.koach.get("/api/exercises"))
    squat = next(e["id"] for e in exercises["exercises"] if e["name"] == "Back squat")
    await _ok(
        await ada.koach.put(
            f"/api/training-sessions/{entry_id}/exercise-notes/{squat}",
            json={"note": "Hip twinge private"},
        )
    )
    sender = RecordingPushSender()
    await _send_due(sessions, sender, _at(MONDAY, 18, 0))
    (push,) = sender.pushes
    assert push["notification"]["body"] == (
        "Lower A is still in progress. Finish it when you're done."
    )
    assert "twinge" not in str(push)

    off = "2026-12-01"
    planned = await _plan(ada, "Upper A", off)
    await _ok(
        await ada.koach.put(
            f"/api/off-days/{off}", json={"remove_plan_item_ids": [planned["id"]]}
        )
    )
    assert await _send_due(sessions, sender, _at(off, 18, 0)) == {"nothing_due": 1}
    assert len(sender.pushes) == 1


async def test_a_gone_device_is_removed(browsers, sessions, owner_engine):
    ada, user_id = await _signed_in(browsers)
    await _reminders_on(ada)
    await _plan(ada, "Upper A")
    gone = RecordingPushSender(PushResult.GONE)
    assert await _send_due(sessions, gone, _at(MONDAY, 18, 0)) == {"gone": 1}
    devices = "SELECT count(*) FROM push_devices WHERE user_id = :u"
    assert await _scalar(owner_engine, devices, u=user_id) == 0
    # With no device left, nobody is scheduled.
    await _plan(ada, "Lower A", "2026-12-01")
    assert await _send_due(sessions, gone, _at("2026-12-01", 18, 0)) == {}


async def test_logging_names_whats_missing_and_is_quiet_when_all_is_in(
    browsers, sessions
):
    ada, _ = await _signed_in(browsers)
    await _reminders_on(ada, workout_at=None, logging_at="20:30")
    season = await _season(ada)
    added = await _ok(await ada.koach.post("/api/goals", json=_goal(season["id"])))
    system_id = added["system"]["id"]
    await _habit(ada, system_id)
    await _habit(
        ada,
        system_id,
        title="Lift ≥ 3/week",
        period="week",
        measure="count",
        matcher="training",
        measurement_kind=None,
        activity_type="strength",
    )
    sender = RecordingPushSender()
    await _send_due(sessions, sender, _at(MONDAY, 20, 30))
    (push,) = sender.pushes
    # A weekly habit isn't a daily miss.
    assert push["notification"]["body"] == (
        "Nothing logged for food today · 8,000 steps not recorded."
    )

    day = "2026-12-01"
    await _ok(
        await ada.koach.post(
            "/api/meals",
            json={
                "id": str(uuid4()),
                "local_date": day,
                "description": "Oats",
                "totals": {"calories": "400"},
            },
        )
    )
    await _ok(
        await ada.koach.post(
            "/api/measurements",
            json={
                "id": str(uuid4()),
                "kind": "steps",
                "local_date": day,
                "value": {"value": "9000", "unit": "count"},
            },
        )
    )
    assert await _send_due(sessions, sender, _at(day, 20, 30)) == {"nothing_due": 1}
    assert len(sender.pushes) == 1

    # An off day with nothing logged: no logging reminder either.
    off = "2026-12-02"
    await _ok(
        await ada.koach.put(f"/api/off-days/{off}", json={"remove_plan_item_ids": []})
    )
    assert await _send_due(sessions, sender, _at(off, 20, 30)) == {"nothing_due": 1}
    assert len(sender.pushes) == 1


@pytest.fixture
def ticking(monkeypatch):
    """The job's own tick, with a fake push service and no schedule held."""
    sender = RecordingPushSender()
    monkeypatch.setattr(reminders, "configured_sender", lambda: sender)
    monkeypatch.setattr(reminders, "_schedule", None)
    monkeypatch.setattr(reminders, "_handled", set())
    return sender


async def test_the_tick_survives_a_deleted_user_and_reads_changes(
    browsers, sessions, ticking, monkeypatch
):
    ada, _ = await _signed_in(browsers)
    grace, grace_id = await _signed_in(browsers, "grace")
    for browser in (ada, grace):
        await _reminders_on(browser)
        await _plan(browser, "Upper A")
    # The first tick reads and holds the schedule; nothing is due yet.
    assert await reminders.tick(sessions, _at(MONDAY, 17, 0)) == {}
    assert reminders._schedule is not None

    # Ada deletes her data on another machine, so this one's schedule still
    # holds her: her claim fails, and Grace's reminder still goes.
    with monkeypatch.context() as m:
        m.setattr(reminders, "changed", lambda: None)
        assert (await ada.koach.post("/api/delete-all-my-data")).status_code == 200
    sent = await reminders.tick(sessions, _at(MONDAY, 18, 0))
    assert sent == {"delivered": 1, "claim_failed": 1}
    assert [p["user_id"] for p in ticking.pushes] == [str(grace_id)]
    # The next tick doesn't send Grace's again.
    assert await reminders.tick(sessions, _at(MONDAY, 18, 5)) == {"claim_failed": 1}

    # A change made here is read at the next tick.
    await _ok(
        await grace.koach.put(
            "/api/reminders", json={"workout_at": "18:00", "logging_at": "20:30"}
        )
    )
    assert reminders._schedule is None
    sent = await reminders.tick(sessions, _at(MONDAY, 20, 30))
    assert sent == {"delivered": 1}
    assert ticking.pushes[-1]["notification"]["tag"] == f"logging-{MONDAY}"


async def test_settings_and_devices_are_the_persons(browsers, owner_engine):
    ada, ada_id = await _signed_in(browsers)
    grace, grace_id = await _signed_in(browsers, "grace")
    off = await _ok(await ada.koach.get("/api/reminders"))
    # Reminders start off.
    assert (off["workout_at"], off["logging_at"]) == (None, None)
    bad = await ada.koach.put(
        "/api/reminders", json={"workout_at": "18:00:30", "logging_at": None}
    )
    assert bad.status_code == 422
    for endpoint in ("https://evil.example/push", "http://web.push.apple.com/x"):
        refused = await ada.koach.post(
            "/api/push-devices", json={"endpoint": endpoint, "keys": KEYS}
        )
        assert refused.status_code == 422, refused.text
    refused = await ada.koach.post(
        "/api/push-devices",
        json={
            "endpoint": "https://web.push.apple.com/x",
            "keys": {**KEYS, "auth": "short"},
        },
    )
    assert refused.status_code == 422

    # The same browser registered again by another person moves to them.
    body = {"endpoint": "https://web.push.apple.com/shared", "keys": KEYS}
    first = await _ok(await ada.koach.post("/api/push-devices", json=body))
    moved = await _ok(await grace.koach.post("/api/push-devices", json=body))
    assert moved["id"] == first["id"]
    owner = "SELECT user_id FROM push_devices WHERE id = :d"
    assert await _scalar(owner_engine, owner, d=first["id"]) == grace_id
    # Ada can't remove Grace's device; Grace can.
    assert (
        await ada.koach.delete(f"/api/push-devices/{first['id']}")
    ).status_code == 204
    assert await _scalar(owner_engine, owner, d=first["id"]) == grace_id
    await grace.koach.delete(f"/api/push-devices/{first['id']}")
    assert await _scalar(owner_engine, owner, d=first["id"]) is None

    # Knowing another person's endpoint, without its keys, takes nothing over.
    taken = {"endpoint": "https://web.push.apple.com/grace", "keys": KEYS}
    await _ok(await grace.koach.post("/api/push-devices", json=taken))
    other = {**KEYS, "auth": "AAAAAAAAAAAAAAAAAAAAAA"}
    stolen = await ada.koach.post("/api/push-devices", json={**taken, "keys": other})
    assert stolen.status_code == 409, stolen.text

    # At most 10 devices each: the least recently seen goes.
    for n in range(11):
        await _ok(
            await ada.koach.post(
                "/api/push-devices",
                json={"endpoint": f"https://web.push.apple.com/ada-{n}", "keys": KEYS},
            )
        )
    endpoints = await _scalar(
        owner_engine,
        "SELECT array_agg(endpoint ORDER BY endpoint) FROM push_devices"
        " WHERE user_id = :u",
        u=ada_id,
    )
    assert len(endpoints) == 10
    assert "https://web.push.apple.com/ada-0" not in endpoints
    assert ada_id != grace_id
