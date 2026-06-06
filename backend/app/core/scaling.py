"""Raw→EU scaling (JSON contracts §1).

Cache/history/UI always carry the EU value; the raw is not exposed. The inverse
(EU→raw) is applied before writing to the PLC.
"""

from __future__ import annotations

import math


def apply_scaling(scaling_type: str | None, scaling: dict | None, raw: object) -> object:
    """Convert a raw reading to engineering units. Non-numeric values pass through."""
    if scaling_type in (None, "none") or scaling is None:
        return raw
    if not isinstance(raw, (int, float)) or isinstance(raw, bool):
        return raw

    raw_min = scaling["raw_min"]
    raw_max = scaling["raw_max"]
    eu_min = scaling["eu_min"]
    eu_max = scaling["eu_max"]
    clamp = scaling.get("clamp", True)
    span = raw_max - raw_min
    if span == 0:
        return eu_min

    if scaling_type == "linear":
        eu = eu_min + (raw - raw_min) / span * (eu_max - eu_min)
    elif scaling_type == "sqrt":
        f = (raw - raw_min) / span
        f = max(f, 0.0)
        eu = eu_min + math.sqrt(f) * (eu_max - eu_min)
    else:
        return raw

    if clamp:
        lo, hi = min(eu_min, eu_max), max(eu_min, eu_max)
        eu = max(lo, min(hi, eu))
    return eu


def invert_scaling(scaling_type: str | None, scaling: dict | None, eu: object) -> object:
    """Convert an EU value back to raw (used before writing to the PLC)."""
    if scaling_type in (None, "none") or scaling is None:
        return eu
    if not isinstance(eu, (int, float)) or isinstance(eu, bool):
        return eu

    raw_min = scaling["raw_min"]
    raw_max = scaling["raw_max"]
    eu_min = scaling["eu_min"]
    eu_max = scaling["eu_max"]
    eu_span = eu_max - eu_min
    if eu_span == 0:
        return raw_min

    if scaling_type == "linear":
        return raw_min + (eu - eu_min) / eu_span * (raw_max - raw_min)
    if scaling_type == "sqrt":
        frac = (eu - eu_min) / eu_span
        return raw_min + (frac * frac) * (raw_max - raw_min)
    return eu
