from __future__ import annotations

from app.core.config import Settings
from app.domain.models import SignalType
from app.services.tv_adapter import (
    TradingViewAlert,
    map_tv_to_signal_type,
    normalize_symbol,
    tradingview_to_signal_contract,
)


def test_normalize_symbol_strips_perp_suffix() -> None:
    assert normalize_symbol("DOGEUSDT.P") == "DOGEUSDT"
    assert normalize_symbol("btc_usdt") == "BTCUSDT"


def test_map_tv_entry_long() -> None:
    assert map_tv_to_signal_type(action="buy", position="long") == SignalType.LONG_ENTRY


def test_map_tv_exit_long() -> None:
    assert map_tv_to_signal_type(action="sell", position="flat") == SignalType.LONG_EXIT


def test_map_tv_entry_short() -> None:
    assert map_tv_to_signal_type(action="sell", position="short") == SignalType.SHORT_ENTRY


def test_tradingview_to_contract(tmp_path) -> None:
    from tests.conftest import make_settings

    settings = make_settings(tmp_path)
    alert = TradingViewAlert(
        ticker="DOGEUSDT.P",
        action="buy",
        position="long",
        size="1398856.571",
        price="0.07160",
        comment="Entry Long by Conv+Kumo",
    )
    contract = tradingview_to_signal_contract(alert, settings)
    assert contract.symbol == "DOGEUSDT"
    assert contract.signal == SignalType.LONG_ENTRY
    assert contract.price == 0.0716
    assert contract.strategy == settings.strategy_name
