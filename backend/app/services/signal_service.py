from __future__ import annotations

import asyncio
import logging
from typing import Any

from app.core.config import Settings
from app.core.exceptions import QueueFullError, SignatureVerificationError
from app.core.security import verify_webhook_signature
from app.core.time import signal_age_ms, utc_now_ms
from app.domain.models import OrderType, QueuedSignal, SignalContract, SignalGateResult
from app.repositories.sqlite import SQLiteRepository
from app.services.order_preview import estimate_planned_order

logger = logging.getLogger(__name__)


class SignalService:
    def __init__(
        self,
        settings: Settings,
        repository: SQLiteRepository,
        queue: asyncio.Queue[QueuedSignal],
        notifier: Any | None = None,
    ) -> None:
        self.settings = settings
        self.repository = repository
        self.queue = queue
        self.notifier = notifier

    def _business_rule_reject_reason(self, signal: SignalContract, age_ms: int) -> str | None:
        if signal.strategy != self.settings.strategy_name:
            return "unsupported_strategy"
        if signal.symbol != self.settings.trading_symbol:
            return "invalid_symbol"
        if signal.timeframe != self.settings.timeframe:
            return "invalid_timeframe"
        if signal.order_type != OrderType.MARKET:
            return "unsupported_order_type"
        if age_ms > self.settings.max_signal_age_ms:
            return "signal_too_old"
        if age_ms < -5_000:
            return "signal_timestamp_in_future"
        return None

    async def accept_signal(self, signal: SignalContract) -> SignalGateResult:
        payload = signal.signing_payload()
        if not verify_webhook_signature(payload, signal.signature, self.settings.webhook_secret):
            raise SignatureVerificationError("invalid webhook signature")

        now_ms = utc_now_ms()
        age_ms = signal_age_ms(signal.timestamp_ms, now_ms)
        reject_reason = self._business_rule_reject_reason(signal, age_ms)
        if reject_reason is not None:
            inserted = self.repository.insert_signal(
                signal,
                status="ignored",
                reason=reject_reason,
                received_at_ms=now_ms,
                processed_at_ms=now_ms,
            )
            if not inserted:
                return SignalGateResult(
                    status="ignored",
                    message="Duplicate signal ignored",
                    nonce=signal.nonce,
                    reason="duplicate_nonce",
                    queue_depth=self.queue.qsize(),
                )
            self.repository.add_event(
                level="warn",
                source="webhook",
                message=f"Signal ignored: {reject_reason}",
                payload={"nonce": signal.nonce, "signal": signal.signal.value, "reason": reject_reason},
            )
            return SignalGateResult(
                status="ignored",
                message="Signal ignored",
                nonce=signal.nonce,
                reason=reject_reason,
                queue_depth=self.queue.qsize(),
            )

        inserted = self.repository.insert_signal(signal, status="queued", received_at_ms=now_ms)
        if not inserted:
            self.repository.add_event(
                level="warn",
                source="webhook",
                message="Duplicate signal ignored",
                payload={"nonce": signal.nonce},
            )
            return SignalGateResult(
                status="ignored",
                message="Duplicate signal ignored",
                nonce=signal.nonce,
                reason="duplicate_nonce",
                queue_depth=self.queue.qsize(),
            )

        planned = estimate_planned_order(self.settings, signal)
        self.repository.merge_signal_payload(signal.nonce, {"planned_order": planned})

        queued_signal = QueuedSignal(signal=signal, received_at_ms=now_ms, raw_payload=signal.to_repository_payload())
        try:
            self.queue.put_nowait(queued_signal)
        except asyncio.QueueFull as exc:
            self.repository.update_signal_status(
                signal.nonce,
                status="rejected",
                reason="queue_full",
                processed_at_ms=utc_now_ms(),
            )
            self.repository.add_event(
                level="error",
                source="webhook",
                message="Signal queue full",
                payload={"nonce": signal.nonce},
            )
            raise QueueFullError("signal queue is full") from exc

        logger.info("Signal accepted nonce=%s symbol=%s signal=%s", signal.nonce, signal.symbol, signal.signal.value)
        self.repository.add_event(
            level="info",
            source="webhook",
            message=f"Signal accepted: {signal.signal.value}",
            payload={
                "nonce": signal.nonce,
                "symbol": signal.symbol,
                "signal": signal.signal.value,
                "planned_order": planned,
            },
        )
        if self.notifier is not None:
            await self.notifier.notify_signal_received(signal, planned, mode=self.settings.exchange_mode)

        return SignalGateResult(
            status="received",
            message="Signal accepted for processing",
            nonce=signal.nonce,
            queue_depth=self.queue.qsize(),
        )
