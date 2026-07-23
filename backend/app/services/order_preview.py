from __future__ import annotations

from typing import Any

from app.core.config import Settings
from app.domain.models import InstrumentSpec, PositionSide, SignalContract, SignalType, TradingAction
from app.services.sizing import bracket_prices, calculate_contract_quantity, notional_from_balance_pct


def _intended_side_for_signal(signal: SignalType) -> PositionSide | None:
    if signal in {SignalType.LONG_ENTRY, SignalType.RE_ENTRY_LONG}:
        return PositionSide.LONG
    if signal in {SignalType.SHORT_ENTRY, SignalType.RE_ENTRY_SHORT}:
        return PositionSide.SHORT
    return None


def estimate_planned_order(settings: Settings, signal: SignalContract) -> dict[str, Any]:
    """Lightweight plan at webhook accept time (uses signal.price; notional may be estimate)."""
    price = float(signal.price)
    side = _intended_side_for_signal(signal.signal)
    size_mode = settings.order_size_mode
    if size_mode == "balance_pct":
        notional_note = f"{settings.order_size_balance_pct}% of available USDT (exact qty at execution)"
        notional_est = settings.order_size_usdt
    else:
        notional_note = f"fixed ORDER_SIZE_USDT={settings.order_size_usdt}"
        notional_est = settings.order_size_usdt
    qty_est = round(notional_est / price, 6) if price > 0 else None
    plan: dict[str, Any] = {
        "stage": "accepted",
        "signal": signal.signal.value,
        "symbol": signal.symbol,
        "tv_price": price,
        "order_type": "MARKET",
        "leverage": settings.leverage,
        "margin_mode": settings.margin_mode,
        "size_mode": size_mode,
        "size_note": notional_note,
        "notional_usdt_estimate": notional_est,
        "quantity_estimate": qty_est,
        "exchange_mode": settings.exchange_mode,
    }
    if side in {PositionSide.LONG, PositionSide.SHORT}:
        sl, tp = bracket_prices(
            side,
            price,
            stop_loss_pct=settings.stop_loss_pct,
            take_profit_pct=settings.take_profit_pct,
        )
        plan["intended_side"] = side.value
        plan["stop_loss"] = sl
        plan["take_profit"] = tp
        plan["stop_loss_pct"] = settings.stop_loss_pct
        plan["take_profit_pct"] = settings.take_profit_pct
    else:
        plan["intended_side"] = "CLOSE_OR_FLAT"
        plan["note"] = "Exit/close — uses full open position size"
    return plan


def build_pre_order_detail(
    settings: Settings,
    signal: SignalContract,
    *,
    action: TradingAction,
    reference_price: float,
    available_balance: float | None,
    instrument: InstrumentSpec,
    position_qty: float = 0.0,
) -> dict[str, Any]:
    """Exact planned order computed just before exchange call."""
    detail: dict[str, Any] = {
        "stage": "pre_order",
        "signal": signal.signal.value,
        "action": action.value,
        "symbol": signal.symbol,
        "order_type": "MARKET",
        "leverage": settings.leverage,
        "margin_mode": settings.margin_mode,
        "reference_price": reference_price,
        "exchange_mode": settings.exchange_mode,
        "size_mode": settings.order_size_mode,
    }
    open_actions = {
        TradingAction.OPEN_LONG,
        TradingAction.OPEN_SHORT,
        TradingAction.REVERSE_TO_LONG,
        TradingAction.REVERSE_TO_SHORT,
    }
    if action in open_actions:
        if settings.order_size_mode == "balance_pct" and available_balance is not None:
            notional = notional_from_balance_pct(available_balance, settings.order_size_balance_pct)
            detail["available_balance"] = available_balance
            detail["balance_pct"] = settings.order_size_balance_pct
        else:
            notional = settings.order_size_usdt
        quantity = calculate_contract_quantity(notional, reference_price, instrument)
        side = PositionSide.LONG if action in {TradingAction.OPEN_LONG, TradingAction.REVERSE_TO_LONG} else PositionSide.SHORT
        sl, tp = bracket_prices(
            side,
            reference_price,
            stop_loss_pct=settings.stop_loss_pct,
            take_profit_pct=settings.take_profit_pct,
            price_tick=instrument.price_tick,
        )
        detail.update(
            {
                "side": side.value,
                "notional_usdt": notional,
                "quantity": quantity,
                "stop_loss": sl,
                "take_profit": tp,
                "reduce_only": False,
            }
        )
    else:
        detail.update(
            {
                "side": "FLAT",
                "quantity": position_qty,
                "reduce_only": True,
                "close_position": True,
                "note": "Closing full position at market",
            }
        )
    return detail


def build_filled_order_detail(trade_raw: dict[str, Any] | None, *, trade_fields: dict[str, Any]) -> dict[str, Any]:
    bracket = {}
    if isinstance(trade_raw, dict):
        bracket = trade_raw.get("bracket") or {}
        if not isinstance(bracket, dict):
            bracket = {}
    return {
        "stage": "filled",
        **trade_fields,
        "stop_loss": bracket.get("stop_loss"),
        "take_profit": bracket.get("take_profit"),
        "bracket_entry": bracket.get("entry"),
    }


def merge_signal_plan_into_payload(payload: dict[str, Any], plan: dict[str, Any], key: str = "planned_order") -> dict[str, Any]:
    out = dict(payload) if isinstance(payload, dict) else {}
    out[key] = plan
    return out


def action_label(action: str | None) -> str:
    return (action or "—").replace("_", " ")
