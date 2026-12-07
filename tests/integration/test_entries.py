"""Entries and measurements (T11, ADR 0006, TDD 5.3).

Signs in through the real Keycloak, as tests/integration/test_profile.py does,
and drives agents through the services with an agent actor, as the tool
catalog (T19) will.
"""

import asyncio
import json
from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from koach.dtos.entries import MeasurementEdit, MeasurementIn
from koach.repositories.base import ConflictError
from koach.services import entries
from koach.services.entries import Quantity
from koach.services.unit_of_work import Actor
from tests.integration import test_auth
from tests.integration.test_progress import _statements

_scalar = test_auth._scalar
_sign_in_settings = test_auth._sign_in_settings
app = test_auth.app
browsers = test_auth.browsers
sessions = test_auth.sessions

pytestmark = pytest.mark.anyio

SUNDAY = date(2026, 11, 29)
SATURDAY = date(2026, 11, 28)


async def _signed_in(browsers, username: str = "ada"):
    browser = browsers()
    await browser.sign_in(username)
    return browser, UUID((await browser.me()).json()["user_id"])


def _values(recorded: entries.RecordedEntry):
    assert recorded.measurement is not None
    return recorded.measurement


def _person(user_id: UUID) -> Actor:
    return Actor(user_id=user_id, source="person", interface="web")


def _agent(user_id: UUID, agent_id: str = "koach") -> Actor:
    return Actor(user_id=user_id, source="agent", interface="agent", agent_id=agent_id)


async def _day(browser, day: date) -> list[dict]:
    response = await browser.koach.get(
        "/api/entries", params={"from": day.isoformat(), "to": day.isoformat()}
    )
    assert response.status_code == 200, response.text
    return response.json()["entries"]


async def test_the_minimal_entry_needs_only_kind_date_and_source(browsers):
    ada, _ = await _signed_in(browsers)
    entry_id = str(uuid4())
    body = {"id": entry_id, "kind": "body_weight", "local_date": "2026-11-29"}
    recorded = await ada.koach.post("/api/measurements", json=body)
    assert recorded.status_code == 200, recorded.text
    out = recorded.json()
    assert out["source"] == "person" and out["agent_id"] is None
    assert out["local_time"] is None
    # Unknown stays absent, never 0 (constitution 1.1).
    assert out["measurement"] == {"kind": "body_weight", "value": None, "estimated": []}
    assert [e["id"] for e in await _day(ada, SUNDAY)] == [entry_id]


async def test_a_create_repeats_safely_and_converts_imperial_exactly(
    browsers, owner_engine
):
    ada, _ = await _signed_in(browsers)
    body = {
        "id": str(uuid4()),
        "kind": "body_weight",
        "local_date": "2026-11-29",
        "local_time": "07:15:00",
        "value": {"value": "310", "unit": "lb"},
    }
    first = await ada.koach.post("/api/measurements", json=body)
    assert first.json()["measurement"]["value"] == "140.61363470"
    audited = "SELECT count(*) FROM audit_log WHERE table_name = 'entries'"
    before = await _scalar(owner_engine, audited)
    again = await ada.koach.post("/api/measurements", json=body)
    assert again.status_code == 200 and again.json() == first.json()
    assert await _scalar(owner_engine, audited) == before
    changed = {**body, "value": {"value": "311", "unit": "lb"}}
    conflict = await ada.koach.post("/api/measurements", json=changed)
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "conflict"


async def test_a_second_steps_entry_for_a_date_replaces_the_first(browsers, sessions):
    ada, user_id = await _signed_in(browsers)
    first, second = uuid4(), uuid4()
    for entry_id, steps in ((first, "4100"), (second, "8200")):
        response = await ada.koach.post(
            "/api/measurements",
            json={
                "id": str(entry_id),
                "kind": "steps",
                "local_date": "2026-11-29",
                "value": {"value": steps, "unit": "count"},
            },
        )
        assert response.status_code == 200, response.text
    # An agent replacing the person's total, at the person's word (AGT-5).
    third = uuid4()
    await entries.record_measurement(
        sessions,
        _agent(user_id),
        entry_id=third,
        kind="steps",
        local_date=SUNDAY,
        quantity=Quantity(Decimal(9000), "count"),
    )
    day = await _day(ada, SUNDAY)
    assert [(e["id"], e["measurement"]["value"]) for e in day] == [(str(third), "9000")]
    assert (await ada.koach.get(f"/api/entries/{first}")).status_code == 404


async def test_two_steps_entries_at_once_leave_one(browsers, sessions, owner_engine):
    _, user_id = await _signed_in(browsers)
    ids = [uuid4(), uuid4()]
    await asyncio.gather(
        *(
            entries.record_measurement(
                sessions,
                _person(user_id),
                entry_id=entry_id,
                kind="steps",
                local_date=SUNDAY,
                quantity=Quantity(Decimal(5000 + i), "count"),
            )
            for i, entry_id in enumerate(ids)
        )
    )
    live = await _scalar(
        owner_engine,
        "SELECT count(*) FROM measurements WHERE kind = 'steps'"
        " AND deleted_at IS NULL AND user_id = :u",
        u=user_id,
    )
    assert live == 1
    # The other is kept as deleted, so the audit log shows both values.
    assert await _scalar(owner_engine, "SELECT count(*) FROM measurements") == 2


async def test_sleep_belongs_to_the_wake_day_and_weight_can_repeat(browsers):
    ada, _ = await _signed_in(browsers)
    # Slept Saturday night, woke Sunday: the person records it on Sunday.
    sleep = {
        "id": str(uuid4()),
        "kind": "sleep",
        "local_date": "2026-11-29",
        "value": {"value": "7.5", "unit": "h"},
    }
    assert (await ada.koach.post("/api/measurements", json=sleep)).status_code == 200
    for time, kg in (("07:00:00", "84.2"), ("19:30:00", "85.0")):
        await ada.koach.post(
            "/api/measurements",
            json={
                "id": str(uuid4()),
                "kind": "body_weight",
                "local_date": "2026-11-29",
                "local_time": time,
                "value": {"value": kg, "unit": "kg"},
            },
        )
    sunday = await _day(ada, SUNDAY)
    assert sorted(
        (e["measurement"]["kind"], e["measurement"]["value"]) for e in sunday
    ) == [("body_weight", "84.2"), ("body_weight", "85.0"), ("sleep", "7.5")]
    assert await _day(ada, SATURDAY) == []
    # A second sleep that day replaces the first, as steps do.
    again = {**sleep, "id": str(uuid4()), "value": {"value": "8", "unit": "h"}}
    await ada.koach.post("/api/measurements", json=again)
    sleeps = [e for e in await _day(ada, SUNDAY) if e["measurement"]["kind"] == "sleep"]
    assert [e["measurement"]["value"] for e in sleeps] == ["8"]


async def test_the_newest_weights_read_the_same_however_long_the_log(
    browsers, app_engine
):
    # You lists the newest body weights; a year of other entries must not
    # make that read bigger or slower to query.
    ada, _ = await _signed_in(browsers)

    async def weigh(day: str, time: str | None, kg: str) -> str:
        entry_id = str(uuid4())
        body = {
            "id": entry_id,
            "kind": "body_weight",
            "local_date": day,
            "local_time": time,
            "value": {"value": kg, "unit": "kg"},
        }
        assert (await ada.koach.post("/api/measurements", json=body)).is_success
        return entry_id

    older = await weigh("2026-11-20", "07:00:00", "86.0")
    morning = await weigh("2026-11-29", "07:00:00", "84.2")
    untimed = await weigh("2026-11-29", None, "84.9")
    wednesday = await weigh("2026-11-25", None, "85.1")
    year = {"from": "2025-11-30", "to": "2026-11-29"}
    newest = {**year, "measurement_kind": "body_weight", "limit": "3"}

    async def read() -> tuple[bytes, int]:
        with _statements(app_engine) as seen:
            response = await ada.koach.get("/api/entries", params=newest)
        assert response.status_code == 200, response.text
        return response.content, len(seen)

    # Oldest first; within the 29th an entry without a time comes last (LOG-1).
    body, cost = await read()
    entries_read = [e["id"] for e in json.loads(body)["entries"]]
    assert entries_read == [wednesday, morning, untimed]
    assert older not in entries_read
    for back in range(200):
        steps = {
            "id": str(uuid4()),
            "kind": "steps",
            "local_date": (SUNDAY - timedelta(days=back)).isoformat(),
            "value": {"value": "5000", "unit": "count"},
        }
        assert (await ada.koach.post("/api/measurements", json=steps)).is_success
    assert await read() == (body, cost)


async def test_estimate_marks_follow_who_wrote(browsers, sessions):
    ada, user_id = await _signed_in(browsers)
    agent = _agent(user_id)
    entry_id = uuid4()
    recorded = await entries.record_measurement(
        sessions,
        agent,
        entry_id=entry_id,
        kind="body_weight",
        local_date=SUNDAY,
        quantity=Quantity(Decimal("84"), "kg"),
        estimated=["value"],
    )
    assert _values(recorded).estimated == ["value"]
    # The agent writing the same value, or re-estimating it, keeps the mark.
    for value in (Decimal("84"), Decimal("83.5")):
        edited = await entries.edit_measurement(
            sessions, agent, entry_id, quantity=Quantity(value, "kg")
        )
        assert _values(edited).estimated == ["value"]
    # The agent moving only the date never clears it either.
    edited = await entries.edit_measurement(
        sessions, agent, entry_id, local_date=SATURDAY
    )
    assert _values(edited).estimated == ["value"]
    assert _values(edited).local_date == SATURDAY
    # The person setting the same value makes it theirs.
    person = await ada.koach.patch(
        f"/api/measurements/{entry_id}", json={"value": {"value": "83.5", "unit": "kg"}}
    )
    assert person.status_code == 200, person.text
    assert person.json()["measurement"]["estimated"] == []

    # A value set to absent loses its mark.
    other = uuid4()
    await entries.record_measurement(
        sessions,
        agent,
        entry_id=other,
        kind="body_weight",
        local_date=SUNDAY,
        quantity=Quantity(Decimal("84"), "kg"),
        estimated=["value"],
    )
    cleared = await entries.edit_measurement(sessions, agent, other, quantity=None)
    assert _values(cleared).value is None
    assert _values(cleared).estimated == []


async def test_the_same_write_by_an_agent_and_the_person_stores_different_sources(
    browsers, sessions
):
    ada, user_id = await _signed_in(browsers)
    by_agent, by_person = uuid4(), uuid4()
    await entries.record_measurement(
        sessions,
        _agent(user_id, "claude"),
        entry_id=by_agent,
        kind="body_weight",
        local_date=SUNDAY,
        quantity=Quantity(Decimal("84"), "kg"),
    )
    await entries.record_measurement(
        sessions,
        _person(user_id),
        entry_id=by_person,
        kind="body_weight",
        local_date=SUNDAY,
        quantity=Quantity(Decimal("84"), "kg"),
    )
    sources = {e["id"]: (e["source"], e["agent_id"]) for e in await _day(ada, SUNDAY)}
    assert sources == {
        str(by_agent): ("agent", "claude"),
        str(by_person): ("person", None),
    }
    # No write DTO has a source, and a request that sends one is refused.
    for dto in (MeasurementIn, MeasurementEdit):
        assert not {"source", "agent_id"} & dto.model_fields.keys()
    refused = await ada.koach.post(
        "/api/measurements",
        json={
            "id": str(uuid4()),
            "kind": "steps",
            "local_date": "2026-11-29",
            "source": "agent",
        },
    )
    assert refused.status_code == 422


async def test_a_deleted_entry_is_absent_from_reads(browsers, owner_engine):
    ada, _ = await _signed_in(browsers)
    entry_id = str(uuid4())
    await ada.koach.post(
        "/api/measurements",
        json={"id": entry_id, "kind": "steps", "local_date": "2026-11-29"},
    )
    assert (await ada.koach.delete(f"/api/entries/{entry_id}")).status_code == 204
    assert await _day(ada, SUNDAY) == []
    assert (await ada.koach.get(f"/api/entries/{entry_id}")).status_code == 404
    edit = await ada.koach.patch(f"/api/measurements/{entry_id}", json={})
    assert edit.status_code == 404
    # Deleting again changes nothing; the row stays stored (constitution 6.3).
    assert (await ada.koach.delete(f"/api/entries/{entry_id}")).status_code == 204
    assert await _scalar(owner_engine, "SELECT count(*) FROM entries") == 1


async def test_another_users_entry_is_not_found(browsers):
    ada, _ = await _signed_in(browsers, "ada")
    grace, _ = await _signed_in(browsers, "grace")
    entry_id = str(uuid4())
    await ada.koach.post(
        "/api/measurements",
        json={"id": entry_id, "kind": "steps", "local_date": "2026-11-29"},
    )
    assert (await grace.koach.get(f"/api/entries/{entry_id}")).status_code == 404
    patch = await grace.koach.patch(f"/api/measurements/{entry_id}", json={})
    assert patch.status_code == 404
    assert (await grace.koach.delete(f"/api/entries/{entry_id}")).status_code == 204
    assert len(await _day(ada, SUNDAY)) == 1
    # Reusing Ada's ID is a conflict for Grace, never a view of Ada's entry.
    reuse = await grace.koach.post(
        "/api/measurements",
        json={"id": entry_id, "kind": "steps", "local_date": "2026-11-29"},
    )
    assert reuse.status_code == 409


async def test_moving_a_day_total_onto_a_date_with_one_is_a_conflict(
    browsers, sessions
):
    _, user_id = await _signed_in(browsers)
    saturday, sunday = uuid4(), uuid4()
    for entry_id, day in ((saturday, SATURDAY), (sunday, SUNDAY)):
        await entries.record_measurement(
            sessions, _person(user_id), entry_id=entry_id, kind="steps", local_date=day
        )
    with pytest.raises(ConflictError):
        await entries.edit_measurement(
            sessions, _person(user_id), saturday, local_date=SUNDAY
        )


async def test_units_must_match_the_kind(browsers):
    ada, _ = await _signed_in(browsers)
    for kind, value in (
        ("steps", {"value": "80", "unit": "kg"}),
        ("sleep", {"value": "25", "unit": "h"}),
        ("body_weight", {"value": "-1", "unit": "kg"}),
        ("steps", {"value": "4100.5", "unit": "count"}),
    ):
        refused = await ada.koach.post(
            "/api/measurements",
            json={
                "id": str(uuid4()),
                "kind": kind,
                "local_date": "2026-11-29",
                "value": value,
            },
        )
        assert refused.status_code == 422, kind


async def test_koach_app_can_neither_delete_nor_change_an_entrys_source(
    browsers, app_engine
):
    ada, user_id = await _signed_in(browsers)
    entry_id = str(uuid4())
    await ada.koach.post(
        "/api/measurements",
        json={"id": entry_id, "kind": "steps", "local_date": "2026-11-29"},
    )
    for sql in (
        "DELETE FROM entries",
        "DELETE FROM measurements",
        "UPDATE entries SET source = 'person'",
        "UPDATE measurements SET kind = 'sleep'",
    ):
        async with app_engine.connect() as connection:
            with pytest.raises(DBAPIError, match="permission denied"):
                await connection.execute(text(sql))


async def test_an_edit_meets_the_same_value_rules(browsers):
    ada, _ = await _signed_in(browsers)
    sleep, steps = str(uuid4()), str(uuid4())
    for entry_id, kind in ((sleep, "sleep"), (steps, "steps")):
        await ada.koach.post(
            "/api/measurements",
            json={"id": entry_id, "kind": kind, "local_date": "2026-11-29"},
        )
    for entry_id, value in (
        (sleep, {"value": "25", "unit": "h"}),
        (steps, {"value": "9", "unit": "lb"}),
        (steps, {"value": "4100.5", "unit": "count"}),
    ):
        refused = await ada.koach.patch(
            f"/api/measurements/{entry_id}", json={"value": value}
        )
        assert refused.status_code == 422, value
        assert refused.json()["error"]["details"][0]["field"] == "value"
    assert {e["measurement"]["value"] for e in await _day(ada, SUNDAY)} == {None}


async def test_a_persons_time_only_edit_keeps_an_estimate(browsers, sessions):
    ada, user_id = await _signed_in(browsers)
    entry_id = uuid4()
    await entries.record_measurement(
        sessions,
        _agent(user_id),
        entry_id=entry_id,
        kind="body_weight",
        local_date=SUNDAY,
        quantity=Quantity(Decimal("84"), "kg"),
        estimated=["value"],
    )
    edited = await ada.koach.patch(
        f"/api/measurements/{entry_id}", json={"local_time": "07:30:00"}
    )
    assert edited.status_code == 200, edited.text
    out = edited.json()
    assert (out["local_date"], out["local_time"]) == ("2026-11-29", "07:30:00")
    assert out["measurement"] == {
        "kind": "body_weight",
        "value": "84",
        "estimated": ["value"],
    }


async def test_repeating_a_day_total_returns_it_instead_of_replacing_it(
    browsers, sessions
):
    ada, user_id = await _signed_in(browsers)
    body = {
        "id": str(uuid4()),
        "kind": "steps",
        "local_date": "2026-11-29",
        "value": {"value": "4100", "unit": "count"},
    }
    first = await ada.koach.post("/api/measurements", json=body)
    # A retry after a lost answer, and two at once, all return the same entry.
    responses = [await ada.koach.post("/api/measurements", json=body)]
    responses += await asyncio.gather(
        *(ada.koach.post("/api/measurements", json=body) for _ in range(2))
    )
    assert [r.status_code for r in responses] == [200, 200, 200]
    assert all(r.json() == first.json() for r in responses)
    assert [e["id"] for e in await _day(ada, SUNDAY)] == [body["id"]]
