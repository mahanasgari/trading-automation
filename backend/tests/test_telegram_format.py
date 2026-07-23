from __future__ import annotations

from app.domain.models import PositionSide, SignalType, TradeRecord, TradingAction
from app.services.telegram_bot import (
    format_pre_order_message,
    format_signal_received_message,
    format_trade_message,
)
from app.services.order_preview import estimate_planned_order

from tests.conftest import make_settings, make_signal


def test_format_trade_message_contains_key_fields() -> None:
    trade = TradeRecord(
        signal_nonce="abc",
        strategy="Ichimoku4",
        signal=SignalType.LONG_ENTRY,
        action=TradingAction.OPEN_LONG,
        symbol="DOGEUSDT",
        side=PositionSide.LONG,
        quantity=10.0,
        reference_price=0.07,
        execution_price=0.071,
        order_id="oid-1",
        status="filled",
        raw_response={"bracket": {"stop_loss": 0.0693, "take_profit": 0.0714, "entry": 0.07}},
    )
    text = format_trade_message(trade, mode="mock")
    assert "[MOCK]" in text
    assert "FILLED" in text
    assert "OPEN_LONG" in text
    assert "oid-1" in text
    assert "abc" in text
    assert "SL=" in text


def test_format_signal_and_pre_order_messages(tmp_path) -> None:
    settings = make_settings(tmp_path)
    signal = make_signal(settings, signal="LONG_ENTRY", nonce="fmt-1")
    planned = estimate_planned_order(settings, signal)
    text = format_signal_received_message(signal, planned, mode="mock")
    assert "SIGNAL RECEIVED" in text
    assert "LONG_ENTRY" in text
    assert "SL≈" in text or "SL=" in text

    pre = {
        "action": "OPEN_LONG",
        "symbol": "DOGEUSDT",
        "side": "LONG",
        "quantity": 100,
        "reference_price": 0.07,
        "leverage": 10,
        "margin_mode": "CROSS",
        "notional_usdt": 10,
        "stop_loss": 0.0693,
        "take_profit": 0.0714,
    }
    pre_text = format_pre_order_message(pre, mode="live")
    assert "[LIVE]" in pre_text
    assert "PRE-ORDER" in pre_text
    assert "SL=" in pre_text
