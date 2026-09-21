from typing import Any

import pytest
from pydantic import ValidationError

from koach.dtos.templates import TemplateCreate, TemplateUpdate


def strength_body() -> dict[str, object]:
    return {
        "name": "  Strength A  ",
        "activity_type": "strength",
        "prescription": {
            "schema_version": 1,
            "exercises": [
                {
                    "name": " Squat ",
                    "sets": [
                        {
                            "reps": 5,
                            "load": {
                                "value": "100.500",
                                "unit": "kg",
                                "basis": "total",
                            },
                        }
                    ],
                }
            ],
        },
    }


def test_create_trims_name_and_preserves_exact_prescription() -> None:
    body = TemplateCreate.model_validate(strength_body())

    assert body.name == "Strength A"
    assert body.prescription["exercises"][0]["name"] == "Squat"
    assert body.prescription["exercises"][0]["sets"][0]["load"]["value"] == "100.500"


@pytest.mark.parametrize("name", ["", "  ", "x" * 121])
def test_create_rejects_invalid_names(name: str) -> None:
    payload = strength_body() | {"name": name}
    with pytest.raises(ValidationError):
        TemplateCreate.model_validate(payload)


def test_create_rejects_incompatible_unknown_and_malformed_fields() -> None:
    with pytest.raises(ValidationError, match="exercises"):
        TemplateCreate.model_validate(
            {
                "name": "Ride",
                "activity_type": "ride",
                "prescription": strength_body()["prescription"],
            }
        )
    malformed: Any = strength_body()
    malformed["prescription"]["exercises"][0]["sets"][0]["load"]["value"] = "10.1234"
    with pytest.raises(ValidationError, match="plain decimal string"):
        TemplateCreate.model_validate(malformed)
    with pytest.raises(ValidationError, match="Extra inputs"):
        TemplateCreate.model_validate(strength_body() | {"future": True})


def test_other_activity_omits_blank_optional_targets_and_requires_strict_integers() -> (
    None
):
    body = TemplateCreate.model_validate(
        {
            "name": "Easy ride",
            "activity_type": "ride",
            "prescription": {
                "schema_version": 1,
                "distance": {"value": "12.250", "unit": "mi"},
            },
        }
    )
    assert body.prescription == {
        "schema_version": 1,
        "distance": {"value": "12.250", "unit": "mi"},
    }
    with pytest.raises(ValidationError):
        TemplateCreate.model_validate(
            {
                "name": "Ride",
                "activity_type": "ride",
                "prescription": {"schema_version": 1, "duration_minutes": "30"},
            }
        )


def test_update_requires_a_change_and_revalidates_prescription_with_activity() -> None:
    with pytest.raises(ValidationError, match="at least one"):
        TemplateUpdate.model_validate({})
    with pytest.raises(ValidationError, match="provided together"):
        TemplateUpdate.model_validate({"activity_type": "ride"})
    updated = TemplateUpdate.model_validate(
        {
            "activity_type": "ride",
            "prescription": {"schema_version": 1, "duration_minutes": 45},
        }
    )
    assert updated.prescription == {"schema_version": 1, "duration_minutes": 45}
