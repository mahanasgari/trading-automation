from __future__ import annotations

import asyncio

from app.domain.models import QueuedSignal
from app.exchange.mock import MockExchangeAdapter
from app.repositories.sqlite import SQLiteRepository
from app.services.position_service import PositionService
from app.services.trading_engine import TradingEngine
from app.services.worker import SignalWorker

from tests.conftest import make_settings, make_signal


def test_paused_worker_delays_until_resume(tmp_path) -> None:
    settings = make_settings(tmp_path)
    repository = SQLiteRepository(settings.database_path)
    exchange = MockExchangeAdapter(
        trading_symbol=settings.trading_symbol,
        leverage=settings.leverage,
        margin_mode=settings.margin_mode,
        position_mode=settings.position_mode,
    )
    engine = TradingEngine(settings, exchange, PositionService(exchange), repository)
    queue: asyncio.Queue = asyncio.Queue()
    paused = {"value": True}
    worker = SignalWorker(queue, engine, repository, is_paused=lambda: paused["value"])

    signal = make_signal(settings, nonce="pause-1")
    repository.insert_signal(signal, status="queued")

    async def _run() -> None:
        worker.start(concurrency=1)
        queue.put_nowait(QueuedSignal(signal=signal, received_at_ms=1, raw_payload={}))
        await asyncio.sleep(0.4)
        row = repository.get_signal("pause-1")
        assert row is not None
        assert row["status"] == "queued"
        paused["value"] = False
        await asyncio.sleep(1.0)
        row = repository.get_signal("pause-1")
        assert row is not None
        assert row["status"] in {"processed", "ignored"}
        await worker.stop()

    asyncio.run(_run())
    repository.close()
