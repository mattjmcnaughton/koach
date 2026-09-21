import uuid
from datetime import date

import pytest
from pydantic import ValidationError

from koach.dtos.schedule import PlannedRestCreate, ScheduleWorkoutCreate, WeekQuery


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


@pytest.mark.parametrize(
    "model,payload",
    [
        (
            PlannedRestCreate,
            {"season_id": str(uuid.uuid4()), "planned_on": "2026-09-21", "extra": True},
        ),
        (WeekQuery, {"starts_on": "2026-09-21", "future": "no"}),
        (WeekQuery, {"starts_on": "2026-09-21T00:00:00Z"}),
        (
            PlannedRestCreate,
            {"season_id": str(uuid.uuid4()), "planned_on": "2026-09-21T00:00:00Z"},
        ),
        (
            PlannedRestCreate,
            {"season_id": str(uuid.uuid4()), "planned_on": date(2026, 9, 21)},
        ),
        (
            ScheduleWorkoutCreate,
            {
                "season_id": str(uuid.uuid4()),
                "planned_on": "2026-09-21",
                "name": "Ride",
                "activity_type": "ride",
                "prescription": {"schema_version": True},
            },
        ),
        (
            ScheduleWorkoutCreate,
            {
                "season_id": str(uuid.uuid4()),
                "planned_on": "2026-09-21",
                "name": "Ride",
                "activity_type": "ride",
                "prescription": {"schema_version": 1, "duration_minutes": 10.5},
            },
        ),
        (
            ScheduleWorkoutCreate,
            {
                "season_id": str(uuid.uuid4()),
                "planned_on": "2026-09-21",
                "name": "Ride",
                "activity_type": "ride",
                "prescription": {
                    "schema_version": 1,
                    "distance": {"value": "NaN", "unit": "km"},
                },
            },
        ),
    ],
)
def test_schedule_boundaries_reject_extra_nonliteral_and_nonfinite_values(
    model, payload
) -> None:
    with pytest.raises(ValidationError):
        model.model_validate(payload)


def test_direct_schedule_omits_unknown_optional_measurements() -> None:
    body = ScheduleWorkoutCreate.model_validate(
        {
            "season_id": str(uuid.uuid4()),
            "planned_on": "2026-09-21",
            "name": "Ride",
            "activity_type": "ride",
            "prescription": {
                "schema_version": 1,
                "duration_minutes": None,
                "distance": None,
            },
        }
    )
    assert body.prescription == {"schema_version": 1}


def test_week_start_is_bounded_without_narrowing_planned_dates() -> None:
    plan = ScheduleWorkoutCreate.model_validate(
        {
            "season_id": str(uuid.uuid4()),
            "planned_on": "9999-12-31",
            "name": "Last-day ride",
            "activity_type": "ride",
            "prescription": {"schema_version": 1},
        }
    )
    assert plan.planned_on == date.max
    assert WeekQuery.model_validate({"starts_on": "9999-12-25"}).starts_on == date(
        9999, 12, 25
    )
    with pytest.raises(ValidationError):
        WeekQuery.model_validate({"starts_on": "9999-12-26"})
