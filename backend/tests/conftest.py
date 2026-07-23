from __future__ import annotations

from pathlib import Path
from typing import Any

from app.core.config import Settings
from app.core.security import sign_webhook_payload
from app.core.time import utc_now_ms
from app.domain.models import SignalContract


def make_settings(tmp_path: Path, **overrides: Any) -> Settings:
    base = dict(
        _env_file=None,
        environment="test",
        exchange_mode="mock",
        lbank_api_key="demo-api-key",
        lbank_api_secret="demo-api-secret",
        lbank_base_url="https://lbkperp.lbank.com",
        lbank_product_group="SwapU",
        trading_symbol="DOGEUSDT",
        timeframe="5m",
        strategy_name="Ichimoku4",
        leverage=10,
        order_size_usdt=100.0,
        order_size_mode="fixed",
        order_size_balance_pct=10.0,
        position_mode="ONE_WAY",
        margin_mode="CROSS",
        stop_loss_pct=0.01,
        take_profit_pct=0.02,
        bracket_poll_seconds=0.5,
        webhook_secret="webhook-secret",
        ops_token="ops-token",
        max_signal_age_ms=30_000,
        slippage_tolerance=0.01,
        database_path=tmp_path / "bot.sqlite3",
        queue_maxsize=10,
        worker_concurrency=1,
        http_timeout_seconds=5.0,
        http_retries=3,
        telegram_enabled=False,
        allow_ui_restart=False,
        env_file_path=tmp_path / ".env",
    )
    base.update(overrides)
    return Settings(**base)


def make_signal(settings: Settings, **overrides: Any) -> SignalContract:
    payload: dict[str, Any] = dict(
        strategy=settings.strategy_name,
        signal="LONG_ENTRY",
        symbol=settings.trading_symbol,
        timeframe=settings.timeframe,
        price=0.18231,
        timestamp_ms=utc_now_ms(),
        nonce="nonce-0001",
        order_type="MARKET",
        slippage_tolerance=settings.slippage_tolerance,
    )
    payload.update(overrides)
    signature = sign_webhook_payload(payload, settings.webhook_secret)
    payload["signature"] = signature
    return SignalContract(**payload)
