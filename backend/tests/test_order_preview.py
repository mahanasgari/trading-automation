from __future__ import annotations

from app.domain.models import PositionSide, TradingAction
from app.domain.models import InstrumentSpec
from app.services.order_preview import build_pre_order_detail, estimate_planned_order

from tests.conftest import make_settings, make_signal


def test_estimate_planned_order_long(tmp_path) -> None:
    settings = make_settings(tmp_path)
    signal = make_signal(settings, signal="LONG_ENTRY", nonce="plan-1", price=0.1)
    plan = estimate_planned_order(settings, signal)
    assert plan["intended_side"] == "LONG"
    assert plan["stop_loss"] == 0.1 * 0.99
    assert plan["take_profit"] == 0.1 * 1.02
    assert plan["leverage"] == 10
    assert plan["margin_mode"] == "CROSS"


def test_build_pre_order_detail_open(tmp_path) -> None:
    settings = make_settings(tmp_path, order_size_mode="fixed", order_size_usdt=100)
    signal = make_signal(settings, signal="LONG_ENTRY", nonce="pre-1", price=0.18231)
    instrument = InstrumentSpec(
        symbol="DOGEUSDT",
        min_order_cost=5.0,
        min_order_volume=1.0,
        volume_tick=1.0,
        volume_multiple=1.0,
        price_tick=0.00001,
    )
    detail = build_pre_order_detail(
        settings,
        signal,
        action=TradingAction.OPEN_LONG,
        reference_price=0.18231,
        available_balance=1000.0,
        instrument=instrument,
    )
    assert detail["stage"] == "pre_order"
    assert detail["side"] == PositionSide.LONG.value
    assert detail["quantity"] > 0
    assert detail["stop_loss"] < detail["reference_price"]
    assert detail["take_profit"] > detail["reference_price"]
