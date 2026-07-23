from __future__ import annotations

from app.domain.models import PositionSide, SignalType, TradeRecord, TradingAction
from app.services.telegram_bot import format_trade_message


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
    )
    text = format_trade_message(trade, mode="mock")
    assert "[MOCK]" in text
    assert "OPEN_LONG" in text
    assert "oid-1" in text
    assert "abc" in text
