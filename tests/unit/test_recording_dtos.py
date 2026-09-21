from __future__ import annotations

import uuid

import pytest
from pydantic import TypeAdapter, ValidationError

from koach.dtos.schedule import RecordWorkoutBody

adapter = TypeAdapter(RecordWorkoutBody)


@pytest.mark.parametrize("outcome", ["completed", "partial"])
def test_inherited_outcomes_normalize_optional_actual_fields(outcome: str) -> None:
    session_id = uuid.uuid4()

    body = adapter.validate_python(
        {
            "outcome": outcome,
            "session_id": str(session_id),
            "performed_on": "2026-09-22",
            "duration_minutes": 35,
            "note": "  Felt controlled.  ",
        }
    )

    assert body.session_id == session_id
    assert body.performed_on.isoformat() == "2026-09-22"
    assert body.duration_minutes == 35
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
            "duration_minutes": None,
            "note": None,
        }
    )

    assert body.actual_name == "Easy ride"
    assert body.actual_activity_type.value == "ride"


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
            "duration_minutes": 0,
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
            "session_id": str(uuid.uuid4()),
            "performed_on": "2026-09-22",
            "performance": {"schema_version": 1},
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
)
def test_recording_contract_rejects_incomplete_extra_or_invalid_input(
    payload: dict[str, object],
) -> None:
    with pytest.raises(ValidationError):
        adapter.validate_python(payload)
