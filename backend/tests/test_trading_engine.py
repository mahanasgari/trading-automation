from __future__ import annotations

import asyncio

import pytest

from app.core.exceptions import ExchangeError
from app.domain.models import OrderExecutionResult, PositionSide, PositionSnapshot
from app.exchange.mock import MockExchangeAdapter
from app.repositories.sqlite import SQLiteRepository
from app.services.position_service import PositionService
from app.services.trading_engine import TradingEngine

from tests.conftest import make_settings, make_signal


def test_trading_engine_opens_long_and_records_trade(tmp_path) -> None:
    settings = make_settings(tmp_path)
    repository = SQLiteRepository(settings.database_path)
    exchange = MockExchangeAdapter(
        trading_symbol=settings.trading_symbol,
        leverage=settings.leverage,
        margin_mode=settings.margin_mode,
        position_mode=settings.position_mode,
    )
    position_service = PositionService(exchange)
    engine = TradingEngine(settings, exchange, position_service, repository)

    signal = make_signal(settings, signal="LONG_ENTRY", nonce="engine-long")
    outcome = asyncio.run(engine.process_signal(signal))

    assert outcome.executed is True
    assert outcome.action.value == "OPEN_LONG"
    assert outcome.trade is not None
    assert outcome.position_after["side"] == "LONG"
    assert repository.get_last_trade_at_ms() is not None
    repository.close()


def test_trading_engine_reverses_short_to_long(tmp_path) -> None:
    settings = make_settings(tmp_path)
    repository = SQLiteRepository(settings.database_path)
    exchange = MockExchangeAdapter(
        trading_symbol=settings.trading_symbol,
        leverage=settings.leverage,
        margin_mode=settings.margin_mode,
        position_mode=settings.position_mode,
    )
    exchange.seed_position(
        PositionSnapshot(
            symbol=settings.trading_symbol,
            side=PositionSide.SHORT,
            quantity=100.0,
            entry_price=0.2,
            leverage=settings.leverage,
        )
    )
    position_service = PositionService(exchange)
    engine = TradingEngine(settings, exchange, position_service, repository)

    signal = make_signal(settings, signal="LONG_ENTRY", nonce="engine-reverse")
    outcome = asyncio.run(engine.process_signal(signal))

    assert outcome.executed is True
    assert outcome.action.value == "REVERSE_TO_LONG"
    assert outcome.position_after["side"] == "LONG"
    repository.close()


def test_trading_engine_marks_recovery_needed_when_reverse_open_fails(tmp_path, monkeypatch) -> None:
    settings = make_settings(tmp_path)
    repository = SQLiteRepository(settings.database_path)
    exchange = MockExchangeAdapter(
        trading_symbol=settings.trading_symbol,
        leverage=settings.leverage,
        margin_mode=settings.margin_mode,
        position_mode=settings.position_mode,
    )
    exchange.seed_position(
        PositionSnapshot(
            symbol=settings.trading_symbol,
            side=PositionSide.SHORT,
            quantity=100.0,
            entry_price=0.2,
            leverage=settings.leverage,
        )
    )
    position_service = PositionService(exchange)
    engine = TradingEngine(settings, exchange, position_service, repository)

    async def fail_open_long(*args, **kwargs):
        return OrderExecutionResult(
            success=False,
            status="rejected",
            message="insufficient margin",
            order_id=None,
            symbol=settings.trading_symbol,
            side=PositionSide.LONG,
            quantity=0.0,
            execution_price=None,
            reduce_only=False,
            raw={},
        )

    monkeypatch.setattr(exchange, "open_long", fail_open_long)
    signal = make_signal(settings, signal="LONG_ENTRY", nonce="engine-recovery")
    with pytest.raises(ExchangeError) as exc:
        asyncio.run(engine.process_signal(signal))
    assert "RECOVERY_NEEDED" in str(exc.value)
    repository.close()


def test_trading_engine_ignores_when_slippage_is_too_high(tmp_path) -> None:
    settings = make_settings(tmp_path, slippage_tolerance=0.0001)
    repository = SQLiteRepository(settings.database_path)
    exchange = MockExchangeAdapter(
        trading_symbol=settings.trading_symbol,
        leverage=settings.leverage,
        margin_mode=settings.margin_mode,
        position_mode=settings.position_mode,
    )
    position_service = PositionService(exchange)
    engine = TradingEngine(settings, exchange, position_service, repository)

    signal = make_signal(settings, signal="LONG_ENTRY", nonce="engine-slip", price=1.0)
    outcome = asyncio.run(engine.process_signal(signal))

    assert outcome.executed is False
    assert outcome.status == "ignored"
    assert outcome.message == "slippage_exceeded"
    repository.close()
