# ruff: noqa: F811 -- imported pytest fixtures are intentionally injected by name.
from __future__ import annotations

import copy
import uuid

import pytest

from tests.integration.test_detailed_recording_api import ride_body
from tests.integration.test_recording_api import create_plan
from tests.integration.test_seasons_api import (  # noqa: F401
    client,
    create_season,
    season_app,
    sign_in,
)


async def record(
    client,
    plan: dict[str, object],
    outcome: str,
    *,
    performed_on: str = "2026-09-21",
) -> dict[str, object]:
    body: dict[str, object] = {"outcome": outcome}
    if outcome == "skipped":
        body["reason"] = "Needed recovery."
    else:
        body.update(
            session_id=str(uuid.uuid4()),
            performed_on=performed_on,
            performance=None,
            note=None,
        )
        if outcome == "replaced":
            body.update(actual_name="Easy ride", actual_activity_type="ride")
    response = await client.post(
        f"/api/v1/schedule/workouts/{plan['id']}/record", json=body
    )
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.anyio
async def test_history_lists_sessions_and_skips_once_in_reverse_effective_order(
    client, monkeypatch
) -> None:
    await sign_in(client, monkeypatch)
    previous = await create_season(
        client, name="Previous", starts_on="2025-01-01", ends_on="2025-12-31"
    )
    current = await create_season(client, name="Current", starts_on="2026-01-01")
    completed_plan = await create_plan(client, previous["id"], planned_on="2026-09-20")
    completed = await record(
        client, completed_plan, "completed", performed_on="2026-09-24"
    )
    skipped_plan = await create_plan(
        client,
        current["id"],
        planned_on="2026-09-23",
        name="Recovery run",
        activity_type="run",
    )
    skipped = await record(client, skipped_plan, "skipped")
    untouched = await create_plan(
        client,
        current["id"],
        planned_on="2026-09-25",
        name="Untouched",
        activity_type="walk",
    )
    unplanned_id = uuid.uuid4()
    unplanned_response = await client.post(
        "/api/v1/training/sessions",
        json=ride_body(
            current["id"],
            unplanned_id,
            performed_on="2026-09-22",
            distance="6.500",
        ),
    )
    assert unplanned_response.status_code == 201, unplanned_response.text

    response = await client.get("/api/v1/history")

    assert response.status_code == 200, response.text
    entries = response.json()["entries"]
    assert [(entry["kind"], entry["effective_on"]) for entry in entries] == [
        ("planned", "2026-09-24"),
        ("planned", "2026-09-23"),
        ("unplanned", "2026-09-22"),
    ]
    assert entries[0]["workout"] == completed
    assert entries[1]["workout"] == skipped
    assert entries[2]["session"]["id"] == str(unplanned_id)
    assert entries[2]["session"]["performance"]["distance"]["value"] == "6.500"
    serialized = response.text
    actual = completed["actual_session"]
    assert isinstance(actual, dict)
    assert serialized.count(str(actual["id"])) == 1
    assert str(untouched["id"]) not in serialized


@pytest.mark.anyio
async def test_history_season_filter_preserves_snapshot_and_hides_inaccessible_ids(
    client, monkeypatch
) -> None:
    await sign_in(client, monkeypatch)
    previous = await create_season(client, name="Previous", starts_on="2025-01-01")
    current = await create_season(client, name="Current", starts_on="2026-01-01")
    plan = await create_plan(client, previous["id"], planned_on="2025-08-01")
    original = copy.deepcopy(plan["prescription"])
    saved = await record(client, plan, "partial", performed_on="2025-08-03")
    await record(
        client,
        await create_plan(client, current["id"], planned_on="2026-08-01"),
        "completed",
        performed_on="2026-08-01",
    )

    filtered = await client.get(f"/api/v1/history?season_id={previous['id']}")

    assert filtered.status_code == 200, filtered.text
    assert len(filtered.json()["entries"]) == 1
    entry = filtered.json()["entries"][0]
    assert entry["workout"] == saved
    assert entry["workout"]["prescription"] == original
    assert entry["workout"]["planned_on"] == "2025-08-01"
    assert entry["workout"]["actual_session"]["performed_on"] == "2025-08-03"

    inaccessible = await client.get(f"/api/v1/history?season_id={uuid.uuid4()}")
    assert inaccessible.status_code == 404
