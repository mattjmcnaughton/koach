"""Exact unit conversion (constitution 6.2, U9). Expected values worked by hand."""

from decimal import Decimal, Inexact

import pytest

from koach.domain.units import from_metric, to_metric


@pytest.mark.parametrize(
    ("typed", "unit", "metric"),
    [
        # 310 × 0.45359237 = 140.61363470: "140.6136 kg" in the TDD is this, rounded.
        ("310", "lb", "140.6136347"),
        ("1", "mi", "1.609344"),
        ("12", "in", "30.48"),
        ("16", "fl_oz", "473.176473"),
        ("135.5", "lb", "61.461766135"),
        ("80", "kg", "80"),
    ],
)
def test_imperial_converts_exactly_and_round_trips(typed, unit, metric):
    value = to_metric(Decimal(typed), unit)
    assert isinstance(value, Decimal)
    assert value == Decimal(metric)
    back = from_metric(value, unit)
    assert back == Decimal(typed)
    # Written as typed, not as 3.1E+2.
    assert "E" not in str(back)


def test_310_lb_is_140_6136_kg_at_display_precision():
    assert to_metric(Decimal(310), "lb").quantize(Decimal("0.0001")) == Decimal(
        "140.6136"
    )


def test_input_too_long_to_convert_exactly_is_refused_not_rounded():
    with pytest.raises(Inexact):
        to_metric(Decimal("123456789012345678901234567890123456789012345.1"), "fl_oz")


def test_a_large_whole_value_reads_back_whole():
    assert from_metric(to_metric(Decimal("1E+30"), "lb"), "lb") == Decimal(10**30)
