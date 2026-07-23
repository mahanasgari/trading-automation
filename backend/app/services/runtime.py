from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from typing import Any

from app.core.config import Settings
from app.core.time import utc_now_ms
from app.exchange.base import AbstractExchangeAdapter
from app.exchange.lbank import LBankExchangeAdapter
from app.exchange.mock import MockExchangeAdapter
from app.repositories.sqlite import SQLiteRepository
from app.services.bracket_watcher import BracketWatcher
from app.services.brackets import BracketManager
from app.services.position_service import PositionService
from app.services.signal_service import SignalService
from app.services.telegram_bot import TelegramService
from app.services.trading_engine import TradingEngine
from app.services.worker import SignalWorker

logger = logging.getLogger(__name__)


@dataclass
class Runtime:
    settings: Settings
    repository: SQLiteRepository
    exchange: AbstractExchangeAdapter
    position_service: PositionService
    signal_service: SignalService
    trading_engine: TradingEngine
    worker: SignalWorker
    queue: asyncio.Queue
    telegram: TelegramService
    brackets: BracketManager
    bracket_watcher: BracketWatcher | None = None
    started_at_ms: int = field(default_factory=utc_now_ms)
    worker_tasks: list[asyncio.Task[None]] = field(default_factory=list)
    paused: bool = False

    async def start(self) -> None:
        await self.exchange.warmup()
        await self.exchange.set_leverage(self.settings.trading_symbol, self.settings.leverage)
        try:
            await self.exchange.set_margin_mode(self.settings.trading_symbol, self.settings.margin_mode)
        except Exception as exc:
            logger.warning("Margin mode setup: %s", exc)
            self.repository.add_event(level="warn", source="system", message=f"Margin mode setup: {exc}")
        if not self.worker_tasks or all(task.done() for task in self.worker_tasks):
            self.worker_tasks = self.worker.start(concurrency=self.settings.worker_concurrency)
        self.bracket_watcher = BracketWatcher(self)
        self.bracket_watcher.start()
        await self.telegram.start(self)

    async def shutdown(self) -> None:
        if self.bracket_watcher is not None:
            await self.bracket_watcher.stop()
            self.bracket_watcher = None
        await self.telegram.stop()
        if self.worker_tasks:
            await self.worker.stop()
            self.worker_tasks = []
        await self.exchange.close()
        self.repository.close()

    def pause(self) -> None:
        self.paused = True
        self.repository.add_event(level="warn", source="system", message="Runtime paused")
        logger.info("Runtime paused")

    def resume(self) -> None:
        self.paused = False
        self.repository.add_event(level="info", source="system", message="Runtime resumed")
        logger.info("Runtime resumed")

    def system_status(self) -> dict[str, object]:
        last_error = self.worker.last_error
        telegram_running = bool(getattr(self.telegram, "_app", None) is not None)
        bracket = self.brackets.active
        return {
            "exchange_mode": self.settings.exchange_mode,
            "paused": self.paused,
            "worker_running": self.is_worker_running(),
            "queue_depth": self.queue_depth,
            "db_ok": self.repository.ping(),
            "last_signal_at_ms": self.repository.get_last_signal_at_ms(),
            "last_trade_at_ms": self.repository.get_last_trade_at_ms(),
            "last_error": last_error,
            "telegram_enabled": self.settings.telegram_enabled,
            "telegram_running": telegram_running,
            "webhook_ready": self.settings.webhook_ready,
            "webhook_secret_is_default": self.settings.webhook_secret_is_default,
            "allow_ui_restart": self.settings.allow_ui_restart,
            "symbol": self.settings.trading_symbol,
            "strategy": self.settings.strategy_name,
            "order_size_usdt": self.settings.order_size_usdt,
            "order_size_mode": self.settings.order_size_mode,
            "order_size_balance_pct": self.settings.order_size_balance_pct,
            "leverage": self.settings.leverage,
            "margin_mode": self.settings.margin_mode,
            "stop_loss_pct": self.settings.stop_loss_pct,
            "take_profit_pct": self.settings.take_profit_pct,
            "active_bracket": None
            if bracket is None
            else {
                "side": bracket.side.value,
                "stop_loss": bracket.stop_loss,
                "take_profit": bracket.take_profit,
                "entry_price": bracket.entry_price,
            },
            "started_at_ms": self.started_at_ms,
            "checks": {
                "webhook": "ok" if self.settings.webhook_ready else "warn",
                "worker": "ok" if self.is_worker_running() and not self.paused else ("warn" if self.paused else "error"),
                "exchange": "ok",
                "database": "ok" if self.repository.ping() else "error",
                "telegram": (
                    "ok"
                    if (not self.settings.telegram_enabled) or telegram_running
                    else "warn"
                ),
            },
        }

    @property
    def queue_depth(self) -> int:
        return self.queue.qsize()

    def is_worker_running(self) -> bool:
        return any(task is not None and not task.done() for task in self.worker_tasks)

    async def status_snapshot(self) -> dict[str, Any]:
        position = await self.position_service.refresh_position(self.settings.trading_symbol)
        balance = await self.position_service.get_balance()
        return {
            "exchange_mode": self.settings.exchange_mode,
            "paused": self.paused,
            "queue_depth": self.queue_depth,
            "worker_running": self.is_worker_running(),
            "symbol": self.settings.trading_symbol,
            "position": position.model_dump(mode="json"),
            "balance": balance.model_dump(mode="json"),
            "last_signal_at_ms": self.repository.get_last_signal_at_ms(),
            "last_trade_at_ms": self.repository.get_last_trade_at_ms(),
            "started_at_ms": self.started_at_ms,
        }


def build_runtime(
    settings: Settings,
    *,
    exchange: AbstractExchangeAdapter | None = None,
    repository: SQLiteRepository | None = None,
) -> Runtime:
    repository = repository or SQLiteRepository(settings.database_path)
    queue: asyncio.Queue = asyncio.Queue(maxsize=settings.queue_maxsize)
    exchange = exchange or (
        MockExchangeAdapter(
            trading_symbol=settings.trading_symbol,
            leverage=settings.leverage,
            margin_mode=settings.margin_mode,
            position_mode=settings.position_mode,
        )
        if not settings.is_live_exchange
        else LBankExchangeAdapter(settings)
    )
    position_service = PositionService(exchange)
    signal_service = SignalService(settings, repository, queue)
    telegram = TelegramService(settings)
    brackets = BracketManager()
    trading_engine = TradingEngine(
        settings, exchange, position_service, repository, notifier=telegram, brackets=brackets
    )
    signal_service.notifier = telegram
    worker = SignalWorker(queue, trading_engine, repository, is_paused=lambda: False)
    runtime = Runtime(
        settings=settings,
        repository=repository,
        exchange=exchange,
        position_service=position_service,
        signal_service=signal_service,
        trading_engine=trading_engine,
        worker=worker,
        queue=queue,
        telegram=telegram,
        brackets=brackets,
    )
    worker.is_paused = lambda: runtime.paused
    return runtime
