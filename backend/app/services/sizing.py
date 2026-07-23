from __future__ import annotations

from app.core.exceptions import OrderSizingError
from app.core.math import floor_to_step
from app.domain.models import InstrumentSpec


def calculate_contract_quantity(order_size_usdt: float, execution_price: float, instrument: InstrumentSpec) -> float:
    if order_size_usdt <= 0:
        raise OrderSizingError("order size must be positive")
    if execution_price <= 0:
        raise OrderSizingError("execution price must be positive")
    volume_multiple = instrument.volume_multiple or 1.0
    if volume_multiple <= 0:
        raise OrderSizingError("instrument volume multiple must be positive")

    raw_quantity = order_size_usdt / (execution_price * volume_multiple)
    quantity = raw_quantity
    if instrument.volume_tick and instrument.volume_tick > 0:
        quantity = floor_to_step(raw_quantity, instrument.volume_tick)

    if quantity <= 0:
        raise OrderSizingError("calculated quantity rounded down to zero")
    if instrument.min_order_volume and quantity < instrument.min_order_volume:
        raise OrderSizingError(
            f"calculated quantity {quantity} is below minimum order volume {instrument.min_order_volume}"
        )
    if instrument.max_order_volume and quantity > instrument.max_order_volume:
        raise OrderSizingError(
            f"calculated quantity {quantity} exceeds maximum order volume {instrument.max_order_volume}"
        )

    notional = quantity * execution_price * volume_multiple
    if instrument.min_order_cost and notional < instrument.min_order_cost:
        raise OrderSizingError(f"notional {notional} is below minimum order cost {instrument.min_order_cost}")

    return quantity

