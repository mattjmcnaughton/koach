from decimal import Decimal

import pytest
from pydantic import ValidationError

from koach.dtos.training import (
    ActivityType,
    StrengthPerformance,
    StrengthPrescription,
    validate_performance,
    validate_prescription,
)


def test_strength_prescription_preserves_order_and_exact_decimals() -> None:
    document = validate_prescription(
        ActivityType.STRENGTH,
        {
            "schema_version": 1,
            "duration_minutes": 45,
            "exercises": [
                {
                    "name": "  Squat  ",
                    "sets": [
                        {
                            "reps": 5,
                            "load": {
                                "value": "135.500",
                                "unit": "lb",
                                "basis": "total",
                            },
                        },
                        {},
                    ],
                }
            ],
        },
    )

    assert isinstance(document, StrengthPrescription)
    assert document.exercises[0].name == "Squat"
    assert document.exercises[0].sets[0].load is not None
    assert document.exercises[0].sets[0].load.value == "135.500"
    assert document.exercises[0].sets[1].to_storage() == {}


def test_quick_strength_performance_preserves_unknown_measurements() -> None:
    document = validate_performance(
        "strength",
        {
            "schema_version": 1,
            "duration_minutes": None,
            "exercises": [],
        },
    )

    assert isinstance(document, StrengthPerformance)
    assert document.to_storage() == {"schema_version": 1, "exercises": []}


def test_other_activity_document_allows_empty_quick_log() -> None:
    assert validate_performance("ride", {"schema_version": 1}).to_storage() == {
        "schema_version": 1
    }
    assert validate_prescription("walk", {"schema_version": 1}).to_storage() == {
        "schema_version": 1
    }


def test_null_other_measurements_normalize_to_omission() -> None:
    document = validate_performance(
        "run",
        {"schema_version": 1, "duration_minutes": None, "distance": None},
    )
    assert document.to_storage() == {"schema_version": 1}


@pytest.mark.parametrize(
    ("activity_type", "payload"),
    [
        ("strength", {"schema_version": 1, "distance": {"value": "5", "unit": "km"}}),
        ("ride", {"schema_version": 1, "exercises": []}),
        ("swim", {"schema_version": 1}),
    ],
)
def test_activity_type_rejects_incompatible_documents(
    activity_type: str, payload: dict[str, object]
) -> None:
    with pytest.raises((ValidationError, ValueError)):
        validate_prescription(activity_type, payload)


@pytest.mark.parametrize(
    "payload",
    [
        {"schema_version": 2, "exercises": []},
        {"schema_version": "1", "exercises": []},
        {"schema_version": True, "exercises": []},
        {"schema_version": 1, "exercises": [], "future": True},
        {"schema_version": 1, "duration_minutes": 0, "exercises": []},
        {"schema_version": 1, "duration_minutes": True, "exercises": []},
        {"schema_version": 1, "duration_minutes": 1.5, "exercises": []},
        {"schema_version": 1, "duration_minutes": 1441, "exercises": []},
        {
            "schema_version": 1,
            "exercises": [{"name": " ", "sets": []}],
        },
        {
            "schema_version": 1,
            "exercises": [{"name": "x" * 121, "sets": []}],
        },
        {
            "schema_version": 1,
            "exercises": [{"name": "Squat", "sets": [{"reps": 0}]}],
        },
        {
            "schema_version": 1,
            "exercises": [{"name": "Squat", "sets": [{"reps": True}]}],
        },
        {
            "schema_version": 1,
            "exercises": [{"name": "Squat", "sets": [{"reps": 1.5}]}],
        },
        {
            "schema_version": 1,
            "exercises": [{"name": "Squat", "sets": [{"reps": 1001}]}],
        },
    ],
)
def test_strength_prescription_rejects_invalid_boundaries(
    payload: dict[str, object],
) -> None:
    with pytest.raises(ValidationError):
        StrengthPrescription.model_validate(payload)


def test_workout_document_collection_bounds_are_enforced() -> None:
    too_many_exercises = [
        {"name": f"Exercise {number}", "sets": []} for number in range(31)
    ]
    with pytest.raises(ValidationError):
        StrengthPrescription.model_validate(
            {"schema_version": 1, "exercises": too_many_exercises}
        )

    with pytest.raises(ValidationError):
        StrengthPrescription.model_validate(
            {
                "schema_version": 1,
                "exercises": [
                    {
                        "name": f"Exercise {number}",
                        "sets": [{}] * (50 if number < 6 else 1),
                    }
                    for number in range(7)
                ],
            }
        )

    with pytest.raises(ValidationError):
        StrengthPrescription.model_validate(
            {
                "schema_version": 1,
                "exercises": [{"name": "Squat", "sets": [{}] * 51}],
            }
        )


def test_workout_document_accepts_exact_30_exercises() -> None:
    document = StrengthPerformance.model_validate(
        {
            "schema_version": 1,
            "exercises": [
                {"name": f"Exercise {number}", "sets": []} for number in range(30)
            ],
        }
    )

    assert len(document.exercises) == 30


def test_workout_document_accepts_exact_50_sets_per_exercise() -> None:
    document = StrengthPerformance.model_validate(
        {
            "schema_version": 1,
            "exercises": [
                {
                    "name": "Squat",
                    "sets": [{"reps": 1} for _ in range(50)],
                }
            ],
        }
    )

    assert len(document.exercises[0].sets) == 50


def test_workout_document_accepts_exact_300_total_sets() -> None:
    document = StrengthPerformance.model_validate(
        {
            "schema_version": 1,
            "exercises": [
                {
                    "name": f"Exercise {number}",
                    "sets": [{"reps": 1} for _ in range(50)],
                }
                for number in range(6)
            ],
        }
    )

    assert sum(len(exercise.sets) for exercise in document.exercises) == 300


@pytest.mark.parametrize(
    "value",
    ["-1", "100000.001", "1.0000", "1e2", "NaN", "Infinity", "", 10, Decimal("10")],
)
def test_load_rejects_invalid_decimal_strings(value: object) -> None:
    with pytest.raises(ValidationError):
        StrengthPrescription.model_validate(
            {
                "schema_version": 1,
                "exercises": [
                    {
                        "name": "Squat",
                        "sets": [
                            {
                                "load": {
                                    "value": value,
                                    "unit": "kg",
                                    "basis": "total",
                                }
                            }
                        ],
                    }
                ],
            }
        )


@pytest.mark.parametrize(
    "distance",
    [
        {"value": "0", "unit": "km"},
        {"value": "100000.001", "unit": "mi"},
        {"value": "1.2", "unit": "m"},
        {"value": "NaN", "unit": "km"},
        {"value": "1", "unit": "km", "future": True},
    ],
)
def test_distance_rejects_invalid_values(distance: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        validate_performance("run", {"schema_version": 1, "distance": distance})


@pytest.mark.parametrize(
    "load",
    [
        {"value": "10", "unit": "stone", "basis": "total"},
        {"value": "10", "unit": "kg", "basis": "each"},
        {"value": "10", "unit": "kg"},
    ],
)
def test_load_requires_accepted_unit_and_basis(load: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        StrengthPrescription.model_validate(
            {
                "schema_version": 1,
                "exercises": [{"name": "Squat", "sets": [{"load": load}]}],
            }
        )


def test_actual_set_must_contain_a_recorded_measurement() -> None:
    with pytest.raises(ValidationError):
        StrengthPerformance.model_validate(
            {
                "schema_version": 1,
                "exercises": [{"name": "Squat", "sets": [{}]}],
            }
        )


def test_document_accepts_exact_numeric_limits() -> None:
    strength = StrengthPrescription.model_validate(
        {
            "schema_version": 1,
            "duration_minutes": 1440,
            "exercises": [
                {
                    "name": "x" * 120,
                    "sets": [
                        {
                            "reps": 1000,
                            "load": {
                                "value": "100000",
                                "unit": "kg",
                                "basis": "per_hand",
                            },
                        }
                    ],
                }
            ],
        }
    )
    cardio = validate_prescription(
        "ruck",
        {
            "schema_version": 1,
            "duration_minutes": 1,
            "distance": {"value": "100000", "unit": "mi"},
        },
    )

    assert strength.duration_minutes == 1440
    assert cardio.to_storage()["distance"] == {"value": "100000", "unit": "mi"}


def test_decimal_strings_accept_32_characters_and_preserve_leading_zeroes() -> None:
    value = "0" * 26 + "100000"
    assert len(value) == 32

    strength = StrengthPrescription.model_validate(
        {
            "schema_version": 1,
            "exercises": [
                {
                    "name": "Squat",
                    "sets": [
                        {
                            "load": {
                                "value": value,
                                "unit": "kg",
                                "basis": "total",
                            }
                        }
                    ],
                }
            ],
        }
    )
    cardio = validate_performance(
        "ride",
        {
            "schema_version": 1,
            "distance": {"value": value, "unit": "km"},
        },
    )

    assert strength.exercises[0].sets[0].load is not None
    assert strength.exercises[0].sets[0].load.value == value
    assert cardio.to_storage()["distance"] == {"value": value, "unit": "km"}


@pytest.mark.parametrize("measurement", ["load", "distance"])
def test_decimal_strings_reject_more_than_32_characters(measurement: str) -> None:
    value = "0" * 32 + "1"
    if measurement == "load":
        payload = {
            "schema_version": 1,
            "exercises": [
                {
                    "name": "Squat",
                    "sets": [
                        {
                            "load": {
                                "value": value,
                                "unit": "kg",
                                "basis": "total",
                            }
                        }
                    ],
                }
            ],
        }
        with pytest.raises(ValidationError):
            StrengthPrescription.model_validate(payload)
    else:
        with pytest.raises(ValidationError):
            validate_performance(
                "ride",
                {
                    "schema_version": 1,
                    "distance": {"value": value, "unit": "km"},
                },
            )
