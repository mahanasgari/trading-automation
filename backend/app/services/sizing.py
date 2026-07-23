from __future__ import annotations

from app.core.exceptions import OrderSizingError
from app.core.math import floor_to_step
from app.domain.models import InstrumentSpec, PositionSide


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


def notional_from_balance_pct(available_balance: float, balance_pct: float) -> float:
    if available_balance <= 0:
        raise OrderSizingError("available balance must be positive for balance_pct sizing")
    if balance_pct <= 0 or balance_pct > 100:
        raise OrderSizingError("ORDER_SIZE_BALANCE_PCT must be between 0 and 100")
    notional = available_balance * (balance_pct / 100.0)
    if notional <= 0:
        raise OrderSizingError("calculated notional from balance percent is zero")
    return notional


def bracket_prices(
    side: PositionSide,
    entry_price: float,
    *,
    stop_loss_pct: float,
    take_profit_pct: float,
    price_tick: float = 0.0,
) -> tuple[float, float]:
    """Return (stop_loss, take_profit) for LONG or SHORT. Percentages are fractions (0.01 = 1%)."""
    if entry_price <= 0:
        raise OrderSizingError("entry price must be positive for brackets")
    if side == PositionSide.LONG:
        stop_loss = entry_price * (1.0 - stop_loss_pct)
        take_profit = entry_price * (1.0 + take_profit_pct)
    elif side == PositionSide.SHORT:
        stop_loss = entry_price * (1.0 + stop_loss_pct)
        take_profit = entry_price * (1.0 - take_profit_pct)
    else:
        raise OrderSizingError("brackets require LONG or SHORT side")
    if price_tick and price_tick > 0:
        stop_loss = floor_to_step(stop_loss, price_tick)
        take_profit = floor_to_step(take_profit, price_tick)
    return stop_loss, take_profit


def bracket_hit(side: PositionSide, mark_price: float, stop_loss: float, take_profit: float) -> str | None:
    """Return 'stop_loss', 'take_profit', or None."""
    if mark_price <= 0:
        return None
    if side == PositionSide.LONG:
        if mark_price <= stop_loss:
            return "stop_loss"
        if mark_price >= take_profit:
            return "take_profit"
    elif side == PositionSide.SHORT:
        if mark_price >= stop_loss:
            return "stop_loss"
        if mark_price <= take_profit:
            return "take_profit"
    return None
