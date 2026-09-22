from __future__ import annotations

import uuid

import pytest
from pydantic import TypeAdapter, ValidationError

from koach.dtos.schedule import (
    CorrectWorkoutBody,
    PlannedWorkoutDTO,
    RecordWorkoutBody,
    UnplannedSessionCreate,
    UnplannedSessionUpdate,
)

adapter = TypeAdapter(RecordWorkoutBody)
correction_adapter = TypeAdapter(CorrectWorkoutBody)


@pytest.mark.parametrize("outcome", ["completed", "partial"])
def test_inherited_outcomes_normalize_optional_actual_fields(outcome: str) -> None:
    session_id = uuid.uuid4()

    body = adapter.validate_python(
        {
            "outcome": outcome,
            "session_id": str(session_id),
            "performed_on": "2026-09-22",
            "performance": {"schema_version": 1, "duration_minutes": 35},
            "note": "  Felt controlled.  ",
        }
    )

    assert body.session_id == session_id
    assert body.performed_on.isoformat() == "2026-09-22"
    assert body.performance == {"schema_version": 1, "duration_minutes": 35}
    assert body.note == "Felt controlled."
    assert not hasattr(body, "actual_name")


def test_skipped_normalizes_blank_reason_without_session_fields() -> None:
    body = adapter.validate_python({"outcome": "skipped", "reason": "   "})

    assert body.reason is None
    assert not hasattr(body, "session_id")


def test_replacement_requires_independent_actual_identity() -> None:
    body = adapter.validate_python(
        {
            "outcome": "replaced",
            "session_id": str(uuid.uuid4()),
            "performed_on": "2026-09-23",
            "actual_name": "  Easy ride  ",
            "actual_activity_type": "ride",
            "performance": None,
            "note": None,
        }
    )

    assert body.actual_name == "Easy ride"
    assert body.actual_activity_type.value == "ride"


def test_planned_record_keeps_detailed_performance_for_server_resolution() -> None:
    performance = {
        "schema_version": 1,
        "duration_minutes": 37,
        "exercises": [
            {
                "name": " Front squat ",
                "sets": [
                    {
                        "reps": 4,
                        "load": {
                            "value": "80.250",
                            "unit": "kg",
                            "basis": "total",
                        },
                    }
                ],
            }
        ],
    }
    body = adapter.validate_python(
        {
            "outcome": "partial",
            "session_id": str(uuid.uuid4()),
            "performed_on": "2026-09-22",
            "performance": performance,
        }
    )

    assert body.performance == performance


def test_unplanned_contract_normalizes_identity_but_defers_performance_type() -> None:
    body = UnplannedSessionCreate.model_validate(
        {
            "session_id": str(uuid.uuid4()),
            "season_id": str(uuid.uuid4()),
            "performed_on": "2025-01-02",
            "name": "  Morning ride  ",
            "activity_type": "ride",
            "performance": {
                "schema_version": 1,
                "duration_minutes": 25,
                "distance": {"value": "6.500", "unit": "km"},
            },
            "note": "  Cold start. ",
        }
    )

    assert body.name == "Morning ride"
    assert body.note == "Cold start."
    assert body.performance == {
        "schema_version": 1,
        "duration_minutes": 25,
        "distance": {"value": "6.500", "unit": "km"},
    }


def test_unplanned_update_normalizes_complete_actual_without_identity_fields() -> None:
    body = UnplannedSessionUpdate.model_validate(
        {
            "performed_on": "2026-09-25",
            "name": "  Evening walk ",
            "activity_type": "walk",
            "performance": {
                "schema_version": 1,
                "distance": {"value": "2.250", "unit": "km"},
            },
            "note": "  Easy. ",
        }
    )

    assert body.name == "Evening walk"
    assert body.note == "Easy."
    assert body.performance == {
        "schema_version": 1,
        "distance": {"value": "2.250", "unit": "km"},
    }


@pytest.mark.parametrize("extra", ["session_id", "season_id", "planned_workout_id"])
def test_unplanned_update_rejects_identity_or_reassignment_fields(extra: str) -> None:
    with pytest.raises(ValidationError):
        UnplannedSessionUpdate.model_validate(
            {
                "performed_on": "2026-09-25",
                "name": "Walk",
                "activity_type": "walk",
                extra: str(uuid.uuid4()),
            }
        )


def test_canonically_equivalent_optional_text_has_one_model_shape() -> None:
    session_id = str(uuid.uuid4())
    base = {
        "outcome": "partial",
        "session_id": session_id,
        "performed_on": "2026-09-22",
    }

    padded = adapter.validate_python({**base, "note": "  Windy. "})
    trimmed = adapter.validate_python({**base, "note": "Windy."})
    blank = adapter.validate_python({**base, "note": "   "})
    omitted = adapter.validate_python(base)

    assert padded.model_dump() == trimmed.model_dump()
    assert blank.model_dump() == omitted.model_dump()


@pytest.mark.parametrize("outcome", ["unrecorded", "skipped"])
def test_no_session_corrections_accept_optional_discard_acknowledgement(
    outcome: str,
) -> None:
    body = correction_adapter.validate_python(
        {
            "outcome": outcome,
            "discard_actual": True,
            **({"reason": "  Recovery. "} if outcome == "skipped" else {}),
        }
    )

    assert body.discard_actual is True
    if outcome == "skipped":
        assert body.reason == "Recovery."


def test_session_correction_is_a_complete_closed_actual_state() -> None:
    session_id = uuid.uuid4()
    body = correction_adapter.validate_python(
        {
            "outcome": "replaced",
            "session_id": str(session_id),
            "performed_on": "2026-09-25",
            "actual_name": "  Evening ride ",
            "actual_activity_type": "ride",
            "performance": {
                "schema_version": 1,
                "distance": {"value": "8.500", "unit": "km"},
            },
            "note": "  Windy. ",
        }
    )

    assert body.session_id == session_id
    assert body.actual_name == "Evening ride"
    assert body.note == "Windy."
    assert body.performance == {
        "schema_version": 1,
        "distance": {"value": "8.500", "unit": "km"},
    }


@pytest.mark.parametrize(
    "payload",
    [
        {"outcome": "unrecorded", "reason": "extra"},
        {"outcome": "skipped", "session_id": str(uuid.uuid4())},
        {
            "outcome": "completed",
            "session_id": str(uuid.uuid4()),
            "performed_on": "2026-09-22",
            "discard_actual": True,
        },
        {
            "outcome": "replaced",
            "session_id": str(uuid.uuid4()),
            "performed_on": "2026-09-22",
            "actual_name": "Ride",
            "actual_activity_type": "ride",
            "season_id": str(uuid.uuid4()),
        },
    ],
    ids=[
        "unrecorded-reason",
        "skip-session",
        "session-discard",
        "season-reassignment",
    ],
)
def test_correction_contract_rejects_fields_outside_target_state(
    payload: dict[str, object],
) -> None:
    with pytest.raises(ValidationError):
        correction_adapter.validate_python(payload)


@pytest.mark.parametrize(
    "payload",
    [
        {"outcome": "completed", "performed_on": "2026-09-22"},
        {
            "outcome": "completed",
            "session_id": str(uuid.uuid4()),
            "performed_on": "2026-09-22T00:00:00Z",
        },
        {
            "outcome": "partial",
            "session_id": str(uuid.uuid4()),
            "performed_on": "2026-09-22",
            "duration_minutes": 35,
        },
        {
            "outcome": "partial",
            "session_id": str(uuid.uuid4()),
            "performed_on": "2026-09-22",
            "duration_minutes": True,
        },
        {
            "outcome": "partial",
            "session_id": str(uuid.uuid4()),
            "performed_on": "2026-09-22",
            "duration_minutes": 1.5,
        },
        {
            "outcome": "partial",
            "session_id": str(uuid.uuid4()),
            "performed_on": "2026-09-22",
            "note": "x" * 2001,
        },
        {
            "outcome": "replaced",
            "session_id": str(uuid.uuid4()),
            "performed_on": "2026-09-22",
            "actual_name": " ",
            "actual_activity_type": "ride",
        },
        {
            "outcome": "skipped",
            "reason": "No time",
            "session_id": str(uuid.uuid4()),
        },
        {"outcome": "skipped", "reason": "No", "actual_name": "Ride"},
        {
            "outcome": "completed",
            "session_id": "not-a-uuid",
            "performed_on": "2026-09-22",
        },
        {
            "outcome": "replaced",
            "session_id": str(uuid.uuid4()),
            "performed_on": "2026-09-22",
            "actual_name": "Ride",
            "actual_activity_type": "swim",
        },
        {
            "outcome": "completed",
            "session_id": str(uuid.uuid4()),
            "performed_on": "2026-09-22",
            "prescription": {"schema_version": 1},
        },
        {
            "outcome": "completed",
            "session_id": str(uuid.uuid4()),
            "performed_on": "2026-09-22",
            "distance": {"value": "1.000", "unit": "mi"},
        },
        {"outcome": "unknown"},
    ],
    ids=[
        "missing-session-id",
        "datetime-not-literal-date",
        "legacy-top-level-duration",
        "bool-duration",
        "float-duration",
        "overlong-note",
        "blank-replacement-name",
        "skipped-session-field",
        "skipped-replacement-field",
        "invalid-session-id",
        "invalid-activity",
        "target-prescription-field",
        "target-distance-field",
        "unknown-outcome",
    ],
)
def test_recording_contract_rejects_incomplete_extra_or_invalid_input(
    payload: dict[str, object],
) -> None:
    with pytest.raises(ValidationError):
        adapter.validate_python(payload)


@pytest.mark.parametrize(
    ("outcome", "outcome_note", "has_session"),
    [
        (None, None, True),
        ("skipped", "Recovery", True),
        ("completed", None, False),
        ("partial", None, False),
        ("replaced", None, False),
        (None, "orphaned reason", False),
        ("completed", "orphaned reason", False),
    ],
    ids=[
        "unrecorded-with-session",
        "skipped-with-session",
        "completed-without-session",
        "partial-without-session",
        "replaced-without-session",
        "unrecorded-with-reason",
        "session-outcome-with-reason",
    ],
)
def test_planned_workout_response_rejects_impossible_recorded_state(
    outcome: str | None,
    outcome_note: str | None,
    has_session: bool,
) -> None:
    actual_session = (
        {
            "id": str(uuid.uuid4()),
            "performed_on": "2026-09-21",
            "name": "Ride",
            "activity_type": "ride",
            "performance": {"schema_version": 1},
            "note": None,
        }
        if has_session
        else None
    )
    payload = {
        "id": str(uuid.uuid4()),
        "season_id": str(uuid.uuid4()),
        "season_name": "Focus",
        "template_id": None,
        "planned_on": "2026-09-21",
        "name": "Ride",
        "activity_type": "ride",
        "prescription": {"schema_version": 1},
        "outcome": outcome,
        "outcome_note": outcome_note,
        "actual_session": actual_session,
    }

    with pytest.raises(ValidationError):
        PlannedWorkoutDTO.model_validate(payload)
