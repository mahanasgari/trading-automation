from __future__ import annotations

import asyncio
import logging
from typing import TYPE_CHECKING, Any

from app.services.sizing import bracket_hit

if TYPE_CHECKING:
    from app.services.runtime import Runtime

logger = logging.getLogger(__name__)


class BracketWatcher:
    """Polls mark price and market-closes when SL/TP is hit."""

    def __init__(self, runtime: Runtime) -> None:
        self.runtime = runtime
        self._task: asyncio.Task[None] | None = None
        self._stopping = False

    def start(self) -> asyncio.Task[None]:
        self._stopping = False
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self._loop(), name="bracket-watcher")
        return self._task

    async def stop(self) -> None:
        self._stopping = True
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def _loop(self) -> None:
        settings = self.runtime.settings
        poll = settings.bracket_poll_seconds
        while not self._stopping:
            try:
                await self._tick()
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("Bracket watcher tick failed")
                self.runtime.repository.add_event(
                    level="error",
                    source="bracket",
                    message="Bracket watcher tick failed",
                )
            await asyncio.sleep(poll)

    async def _tick(self) -> None:
        if self.runtime.paused:
            return
        bracket = self.runtime.brackets.active
        if bracket is None:
            return
        snapshot = await self.runtime.position_service.get_market_snapshot(bracket.symbol)
        mark = snapshot.marked_price or snapshot.last_price or snapshot.reference_price
        if mark is None:
            return
        reason = bracket_hit(bracket.side, float(mark), bracket.stop_loss, bracket.take_profit)
        if reason is None:
            return

        logger.info(
            "Bracket %s hit symbol=%s side=%s mark=%s sl=%s tp=%s",
            reason,
            bracket.symbol,
            bracket.side.value,
            mark,
            bracket.stop_loss,
            bracket.take_profit,
        )
        self.runtime.repository.add_event(
            level="info",
            source="bracket",
            message=f"Bracket {reason} hit @ {mark}",
            payload={
                "reason": reason,
                "symbol": bracket.symbol,
                "side": bracket.side.value,
                "mark": mark,
                "stop_loss": bracket.stop_loss,
                "take_profit": bracket.take_profit,
                "nonce": bracket.signal_nonce,
            },
        )
        # Clear first so concurrent ticks do not double-close
        self.runtime.brackets.clear()
        result = await self.runtime.exchange.close_position(bracket.symbol, reference_price=float(mark))
        if not result.success:
            logger.error("Bracket close failed: %s", result.message)
            self.runtime.repository.add_event(
                level="error",
                source="bracket",
                message=f"Bracket close failed: {result.message or result.status}",
            )
            return
        await self.runtime.position_service.refresh_position(bracket.symbol)
        notifier: Any = self.runtime.telegram
        if notifier is not None and getattr(notifier, "notify_error", None):
            await notifier.notify_error(
                bracket.signal_nonce or "bracket",
                f"{reason} close {bracket.side.value} @ {mark} (sl={bracket.stop_loss} tp={bracket.take_profit})",
            )
