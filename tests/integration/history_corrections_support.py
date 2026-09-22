from __future__ import annotations

import uuid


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


def correction_body(
    outcome: str,
    session_id: uuid.UUID | str | None = None,
    *,
    discard_actual: bool = False,
) -> dict[str, object]:
    if outcome == "unrecorded":
        return {"outcome": outcome, "discard_actual": discard_actual}
    if outcome == "skipped":
        return {
            "outcome": outcome,
            "reason": "  Corrected recovery. ",
            "discard_actual": discard_actual,
        }
    body: dict[str, object] = {
        "outcome": outcome,
        "session_id": str(session_id or uuid.uuid4()),
        "performed_on": "2026-10-28",
        "performance": (
            {
                "schema_version": 1,
                "exercises": [
                    {
                        "name": "Carry",
                        "sets": [
                            {
                                "load": {
                                    "value": "80.250",
                                    "unit": "kg",
                                    "basis": "total",
                                }
                            }
                        ],
                    }
                ],
            }
            if outcome != "replaced"
            else {
                "schema_version": 1,
                "distance": {"value": "9.500", "unit": "km"},
            }
        ),
        "note": "  Corrected note. ",
    }
    if outcome == "replaced":
        body.update(actual_name="Corrected ride", actual_activity_type="ride")
    return body


def unplanned_update_body(
    *,
    name: str = "Evening walk",
    activity_type: str = "walk",
    distance: str = "2.250",
) -> dict[str, object]:
    return {
        "performed_on": "2026-09-25",
        "name": name,
        "activity_type": activity_type,
        "performance": {
            "schema_version": 1,
            "distance": {"value": distance, "unit": "km"},
        },
        "note": "  Corrected unplanned. ",
    }
