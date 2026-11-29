"""What a measurement's value may be, and its metric form (LOG-5, constitution 6.2).

Steps are a whole count, sleep is hours from 0 to 24, and body weight is in kg
or lb, stored in kg exactly. The DTOs and the services both check through here,
so an agent's tool call meets the same rules as the person's form.
"""

from decimal import Decimal
from typing import Literal

from koach.domain.units import to_metric

MeasurementKind = Literal["steps", "sleep", "body_weight"]
MeasurementUnit = Literal["count", "h", "kg", "lb"]

UNITS: dict[MeasurementKind, frozenset[MeasurementUnit]] = {
    "steps": frozenset({"count"}),
    "sleep": frozenset({"h"}),
    "body_weight": frozenset({"kg", "lb"}),
}


def metric_value(
    kind: MeasurementKind, value: Decimal, unit: MeasurementUnit
) -> Decimal:
    """`value` in `unit` as stored for `kind`; ValueError if it can't be one."""
    if unit not in UNITS[kind]:
        raise ValueError(f"{kind} is given in {' or '.join(sorted(UNITS[kind]))}")
    if value < 0:
        raise ValueError("a measurement is 0 or more")
    if kind == "steps" and value != value.to_integral_value():
        raise ValueError("steps are a whole number")
    if kind == "sleep" and value > 24:
        raise ValueError("sleep is at most 24 hours")
    return to_metric(value, "lb") if unit == "lb" else value
