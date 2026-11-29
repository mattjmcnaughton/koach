"""Forecast values in the person's units, WMO names, and the home city's
rounding (T63, R4 TDD 6.2, 6.4, constitution 1.1 and 6.2)."""

from decimal import Decimal

import pytest

from koach.domain.weather import in_units, rounded_degrees, summary


@pytest.mark.parametrize(
    ("value", "quantity", "expected"),
    [
        (7.5, "temperature", 45.5),
        # Below freezing, where adding 32 before scaling would give -41.6.
        (-10, "temperature", 14.0),
        (-40, "temperature", -40.0),
        (14.2, "rain", 0.56),
        # 0.127 mm is 0.005 in: half a hundredth rounds up, not to even.
        (0.127, "rain", 0.01),
        (24, "wind", 14.9),
        (48, "wind", 29.8),
    ],
)
def test_us_values_convert_with_exact_factors(value, quantity, expected):
    assert in_units(value, quantity, "us") == expected


def test_metric_values_pass_through_and_missing_stays_missing():
    assert in_units(14.2, "rain", "metric") == 14.2
    assert in_units(0, "rain", "us") == 0.0
    for units in ("metric", "us"):
        assert in_units(None, "temperature", units) is None


def test_wmo_codes_read_as_plain_names_and_unknown_as_none():
    assert summary(0) == "Clear"
    assert summary(63) == "Rain"
    assert summary(95) == "Thunderstorm"
    assert summary(4) is None
    assert summary(None) is None


@pytest.mark.parametrize(
    ("published", "stored"),
    [
        (40.6501, "40.65"),
        (-73.9496, "-73.95"),
        # Half a hundredth rounds away from zero, both ways, not to even.
        (40.645, "40.65"),
        (-1.545, "-1.55"),
        (0.004, "0.00"),
    ],
)
def test_coordinates_round_to_a_hundredth_of_a_degree(published, stored):
    assert rounded_degrees(published) == Decimal(stored)
