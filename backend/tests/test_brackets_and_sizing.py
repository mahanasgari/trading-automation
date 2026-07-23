from __future__ import annotations

import asyncio

import pytest

from app.core.exceptions import OrderSizingError
from app.domain.models import InstrumentSpec, PositionSide
from app.exchange.mock import MockExchangeAdapter
from app.repositories.sqlite import SQLiteRepository
from app.services.brackets import BracketManager
from app.services.position_service import PositionService
from app.services.sizing import (
    bracket_hit,
    bracket_prices,
    calculate_contract_quantity,
    notional_from_balance_pct,
)
from app.services.trading_engine import TradingEngine

from tests.conftest import make_settings, make_signal


def test_bracket_prices_long_and_short() -> None:
    sl, tp = bracket_prices(PositionSide.LONG, 100.0, stop_loss_pct=0.01, take_profit_pct=0.02)
    assert sl == pytest.approx(99.0)
    assert tp == pytest.approx(102.0)
    sl_s, tp_s = bracket_prices(PositionSide.SHORT, 100.0, stop_loss_pct=0.01, take_profit_pct=0.02)
    assert sl_s == pytest.approx(101.0)
    assert tp_s == pytest.approx(98.0)


def test_bracket_hit_long_short() -> None:
    assert bracket_hit(PositionSide.LONG, 98.5, 99.0, 102.0) == "stop_loss"
    assert bracket_hit(PositionSide.LONG, 102.5, 99.0, 102.0) == "take_profit"
    assert bracket_hit(PositionSide.LONG, 100.0, 99.0, 102.0) is None
    assert bracket_hit(PositionSide.SHORT, 101.5, 101.0, 98.0) == "stop_loss"
    assert bracket_hit(PositionSide.SHORT, 97.5, 101.0, 98.0) == "take_profit"


def test_notional_from_balance_pct() -> None:
    assert notional_from_balance_pct(1_000.0, 10.0) == 100.0
    assert notional_from_balance_pct(1_000.0, 1.0) == 10.0
    with pytest.raises(OrderSizingError):
        notional_from_balance_pct(0.0, 10.0)


def test_config_defaults_cross_and_pct() -> None:
    from app.core.config import Settings

    settings = Settings(_env_file=None, exchange_mode="mock", webhook_secret="x")
    assert settings.margin_mode == "CROSS"
    assert settings.leverage == 10
    assert settings.order_size_mode == "balance_pct"
    assert settings.order_size_balance_pct == 10.0
    assert settings.stop_loss_pct == 0.01
    assert settings.take_profit_pct == 0.02


def test_engine_opens_with_balance_pct_and_arms_bracket(tmp_path) -> None:
    settings = make_settings(
        tmp_path,
        order_size_mode="balance_pct",
        order_size_balance_pct=10.0,
        order_size_usdt=5.0,
    )
    repository = SQLiteRepository(settings.database_path)
    exchange = MockExchangeAdapter(
        trading_symbol=settings.trading_symbol,
        leverage=settings.leverage,
        margin_mode=settings.margin_mode,
        position_mode=settings.position_mode,
        initial_balance=1_000.0,
    )
    brackets = BracketManager()
    engine = TradingEngine(settings, exchange, PositionService(exchange), repository, brackets=brackets)

    outcome = asyncio.run(engine.process_signal(make_signal(settings, signal="LONG_ENTRY", nonce="pct-long")))
    assert outcome.executed is True
    assert brackets.active is not None
    assert brackets.active.side == PositionSide.LONG
    assert brackets.active.stop_loss < brackets.active.entry_price
    assert brackets.active.take_profit > brackets.active.entry_price
    assert outcome.trade is not None
    assert "bracket" in outcome.trade.raw_response
    # 10% of 1000 = 100 USDT notional at ~0.18231 → same qty as fixed 100
    instrument = InstrumentSpec(
        symbol="DOGEUSDT",
        min_order_cost=5.0,
        min_order_volume=1.0,
        volume_tick=1.0,
        volume_multiple=1.0,
    )
    expected = calculate_contract_quantity(100.0, 0.18231, instrument)
    assert outcome.trade.quantity == expected
    repository.close()


def test_bracket_watcher_closes_on_stop_loss(tmp_path) -> None:
    from app.services.bracket_watcher import BracketWatcher
    from app.services.runtime import build_runtime

    settings = make_settings(tmp_path, order_size_mode="fixed", bracket_poll_seconds=0.5)
    runtime = build_runtime(settings)
    exchange = runtime.exchange
    assert isinstance(exchange, MockExchangeAdapter)

    async def _run() -> None:
        await runtime.start()
        try:
            outcome = await runtime.trading_engine.process_signal(
                make_signal(settings, signal="LONG_ENTRY", nonce="watch-sl")
            )
            assert outcome.executed is True
            assert runtime.brackets.active is not None
            # Drive mark below SL
            sl = runtime.brackets.active.stop_loss
            exchange.set_last_price(settings.trading_symbol, sl * 0.99)
            for _ in range(20):
                await asyncio.sleep(0.25)
                pos = await runtime.position_service.refresh_position(settings.trading_symbol)
                if pos.is_flat and runtime.brackets.active is None:
                    break
            pos = await runtime.position_service.refresh_position(settings.trading_symbol)
            assert pos.is_flat
            assert runtime.brackets.active is None
        finally:
            await runtime.shutdown()

    asyncio.run(_run())
