"""How the training digest writes values: in the person's units (agent context).

Pure. Loads read in the exercise's own unit (lb or kg), distances in miles or
km by the person's units, paces per mile or per km, times as m:ss or h:mm:ss.
Unknown is left out, never zero (constitution 1.1).
"""

from collections.abc import Sequence
from decimal import ROUND_HALF_UP, Decimal

from koach.domain.units import Unit, Units, from_metric

PaceUnit = Unit  # "mi" or "km"


def distance_unit(units: Units) -> PaceUnit:
    return "mi" if units == "us" else "km"


def clock(seconds: int | Decimal) -> str:
    """Seconds as "8:04" or "1:02:05", to the nearest second."""
    whole = int(Decimal(seconds).quantize(Decimal(1), ROUND_HALF_UP))
    hours, rest = divmod(whole, 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes}:{secs:02d}"


def _trim(value: Decimal, places: str) -> str:
    shown = value.quantize(Decimal(places), ROUND_HALF_UP).normalize()
    return f"{shown:f}"


def load(kg: Decimal, unit: Unit) -> str:
    """A load in the exercise's unit, as "255 lb" or "102.5 kg"."""
    return f"{_trim(from_metric(kg, unit), '0.1')} {unit}"


def distance(metres: Decimal, unit: PaceUnit) -> str:
    """A distance as "4 mi" or "6.44 km", to two places."""
    return f"{_trim(from_metric(metres / 1000, unit), '0.01')} {unit}"


def pace(seconds: int | Decimal, metres: Decimal, unit: PaceUnit) -> str | None:
    """Time over distance as "7:52/mi"; None for an unknown or zero distance."""
    if not metres:
        return None
    per_unit = Decimal(seconds) / from_metric(metres / 1000, unit)
    return f"{clock(per_unit)}/{unit}"


def pace_range(low_s_per_km: Decimal, high_s_per_km: Decimal, unit: PaceUnit) -> str:
    """A target range stored per km, as "7:45–8:00/mi"."""
    km_per_unit = 1 / from_metric(Decimal(1), unit)
    fast, slow = clock(low_s_per_km * km_per_unit), clock(high_s_per_km * km_per_unit)
    return f"{fast}/{unit}" if fast == slow else f"{fast}–{slow}/{unit}"


def counted(parts: Sequence[str]) -> str:
    """Alike parts counted in order of first appearance: "3×5 @ 255 lb"."""
    counts: dict[str, int] = {}
    for part in parts:
        counts[part] = counts.get(part, 0) + 1
    return ", ".join(part if n == 1 else f"{n}×{part}" for part, n in counts.items())
