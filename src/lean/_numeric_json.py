"""Numeric model inputs shared by the portable viewers and sampled replay."""

from __future__ import annotations

import json
import math
from decimal import Decimal
from typing import Any


def _finite_json_float(token: str) -> float:
    """Reject nonfinite numbers and nonzero weights rounded to structural zero."""
    if not token.isascii():
        raise ValueError("expected ASCII numeric input")
    value = float(token)
    if not math.isfinite(value):
        raise ValueError("JSON number must be finite")
    if value == 0.0 and any(c in "123456789" for c in token.lower().partition("e")[0]):
        raise ValueError("nonzero JSON number underflowed to zero")
    if abs(value) >= 2**53:
        # Decimal and exponent notation can also spell exact integer inputs.
        exact = Decimal(token)
        if exact == exact.to_integral_value() and exact != value:
            raise ValueError("model integers must be exactly representable as float64")
    return value


def _wire_numbers(value: Any) -> Any:
    """Write the exact integer behind a large float, avoiding rounded exponent notation."""
    if isinstance(value, float) and abs(value) >= 2**53 and value.is_integer():
        return int(value)
    if isinstance(value, dict):
        return {key: _wire_numbers(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_wire_numbers(item) for item in value]
    return value


def _canonical_input(data: Any) -> str:
    """Use the same portable bytes for input exports and their digests."""
    return json.dumps(_wire_numbers(data), separators=(",", ":"), sort_keys=True, allow_nan=False)
