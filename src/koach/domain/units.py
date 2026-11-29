"""Exact unit conversion: quantities are stored in metric (constitution 6.2, U9).

A quantity the person types arrives with its unit and is converted to metric
here, with exactly defined factors, so imperial input round-trips unchanged.
Everything is `Decimal`; nothing passes through a float. Rounding is for
display only and happens in the browser (D9).
"""

from decimal import Decimal, Inexact, localcontext
from typing import Literal

Unit = Literal["kg", "lb", "cm", "in", "km", "mi", "ml", "fl_oz"]
# The units a person sees quantities in (D8); stored values are always metric.
Units = Literal["metric", "us"]

# The exact number of metric units (kg, cm, km or ml) in one of each unit.
_FACTORS: dict[Unit, Decimal] = {
    "kg": Decimal(1),
    "lb": Decimal("0.45359237"),
    "cm": Decimal(1),
    "in": Decimal("2.54"),
    "km": Decimal(1),
    "mi": Decimal("1.609344"),
    "ml": Decimal(1),
    "fl_oz": Decimal("29.5735295625"),
}


def to_metric(value: Decimal, unit: Unit) -> Decimal:
    """`value` in `unit`, exactly, in its metric unit: 310 lb is 140.6136347 kg.

    Raises `decimal.Inexact` rather than round, for input too long to convert
    exactly (more than about 38 significant digits).
    """
    with localcontext() as context:
        context.prec = 50
        context.traps[Inexact] = True
        return value * _FACTORS[unit]


def from_metric(value: Decimal, unit: Unit) -> Decimal:
    """A metric `value` in `unit`, the inverse of `to_metric`: 140.6136347 kg is 310 lb.

    Exact for every value `to_metric` made; otherwise rounded to 28 digits,
    which only display rounds further.
    """
    with localcontext() as context:
        context.prec = 50
        result = (value / _FACTORS[unit]).normalize()
    # normalize() writes 310 as 3.1E+2; spell a whole number out.
    return Decimal(int(result)) if result == result.to_integral_value() else result
