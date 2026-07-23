from __future__ import annotations

from decimal import Decimal, ROUND_DOWN


def _as_decimal(value: float | int | str) -> Decimal:
    return Decimal(str(value))


def floor_to_step(value: float, step: float) -> float:
    if step <= 0:
        return value
    decimal_value = _as_decimal(value)
    decimal_step = _as_decimal(step)
    units = (decimal_value / decimal_step).to_integral_value(rounding=ROUND_DOWN)
    return float(units * decimal_step)


def clamp(value: float, minimum: float, maximum: float) -> float:
    return max(minimum, min(maximum, value))


def relative_difference(a: float, b: float) -> float:
    if a == 0:
        return 0.0 if b == 0 else 1.0
    return abs(a - b) / abs(a)

