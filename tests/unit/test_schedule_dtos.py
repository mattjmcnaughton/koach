import uuid
from datetime import date

import pytest
from pydantic import ValidationError

from koach.dtos.schedule import ScheduleWorkoutCreate


def test_template_schedule_accepts_only_template_fields() -> None:
    body = ScheduleWorkoutCreate.model_validate(
        {
            "season_id": str(uuid.uuid4()),
            "planned_on": "2026-09-21",
            "template_id": str(uuid.uuid4()),
        }
    )
    assert body.planned_on == date(2026, 9, 21)
    assert body.name is None


def test_direct_schedule_validates_exact_prescription() -> None:
    body = ScheduleWorkoutCreate.model_validate(
        {
            "season_id": str(uuid.uuid4()),
            "planned_on": "2026-09-21",
            "name": "  Easy ride  ",
            "activity_type": "ride",
            "prescription": {
                "schema_version": 1,
                "distance": {"value": "12.250", "unit": "mi"},
            },
        }
    )
    assert body.name == "Easy ride"
    assert body.prescription == {
        "schema_version": 1,
        "distance": {"value": "12.250", "unit": "mi"},
    }


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"template_id": str(uuid.uuid4()), "name": "Mixed"},
        {"name": "Incomplete", "activity_type": "ride"},
        {
            "name": "Bad",
            "activity_type": "ride",
            "prescription": {
                "schema_version": 1,
                "distance": {"value": "1.2345", "unit": "km"},
            },
        },
    ],
)
def test_schedule_rejects_mixed_incomplete_or_invalid_modes(payload) -> None:
    with pytest.raises(ValidationError):
        ScheduleWorkoutCreate.model_validate(
            {
                "season_id": str(uuid.uuid4()),
                "planned_on": "2026-09-21",
                **payload,
            }
        )
