from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable

from app.core.time import utc_now_ms
from app.domain.models import QueuedSignal
from app.repositories.sqlite import SQLiteRepository
from app.services.trading_engine import TradingEngine

logger = logging.getLogger(__name__)


class SignalWorker:
    def __init__(
        self,
        queue: asyncio.Queue[QueuedSignal],
        trading_engine: TradingEngine,
        repository: SQLiteRepository,
        *,
        is_paused: Callable[[], bool] | None = None,
    ) -> None:
        self.queue = queue
        self.trading_engine = trading_engine
        self.repository = repository
        self.is_paused = is_paused or (lambda: False)
        self.last_processed_at_ms: int | None = None
        self.last_error: str | None = None
        self._tasks: list[asyncio.Task[None]] = []

    def start(self, concurrency: int = 1) -> list[asyncio.Task[None]]:
        if self._tasks and any(not task.done() for task in self._tasks):
            return self._tasks
        workers = max(1, concurrency)
        self._tasks = [
            asyncio.create_task(self.run(), name=f"signal-worker-{index}")
            for index in range(workers)
        ]
        return self._tasks

    async def stop(self) -> None:
        if not self._tasks:
            return
        for task in self._tasks:
            task.cancel()
        for task in self._tasks:
            try:
                await task
            except asyncio.CancelledError:
                pass
        self._tasks = []

    async def run(self) -> None:
        try:
            while True:
                queued = await self.queue.get()
                try:
                    while self.is_paused():
                        await asyncio.sleep(0.5)
                    self.repository.update_signal_status(
                        queued.signal.nonce,
                        status="processing",
                        reason=None,
                        processed_at_ms=utc_now_ms(),
                    )
                    outcome = await self.trading_engine.process_signal(queued.signal)
                    final_status = "processed" if outcome.executed else "ignored"
                    self.repository.update_signal_status(
                        queued.signal.nonce,
                        status=final_status,
                        reason=outcome.message,
                        processed_at_ms=utc_now_ms(),
                    )
                    self.last_processed_at_ms = utc_now_ms()
                except Exception as exc:
                    self.last_error = str(exc)
                    self.repository.update_signal_status(
                        queued.signal.nonce,
                        status="failed",
                        reason=str(exc),
                        processed_at_ms=utc_now_ms(),
                    )
                    self.repository.add_event(
                        level="error",
                        source="worker",
                        message=f"Signal processing failed: {exc}",
                        payload={"nonce": queued.signal.nonce},
                    )
                    logger.exception("Signal processing failed nonce=%s", queued.signal.nonce)
                    notifier = getattr(self.trading_engine, "notifier", None)
                    if notifier is not None:
                        await notifier.notify_error(queued.signal.nonce, str(exc))
                finally:
                    self.queue.task_done()
        except asyncio.CancelledError:
            logger.info("Signal worker stopped")
            raise
