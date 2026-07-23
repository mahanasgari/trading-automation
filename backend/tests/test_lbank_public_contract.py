from __future__ import annotations

import asyncio

import httpx

from app.core.config import Settings
from app.exchange.lbank import LBankClient


def test_public_lbank_contract_shapes() -> None:
    settings = Settings(
        _env_file=None,
        exchange_mode="mock",
        lbank_base_url="https://lbkperp.lbank.com",
        trading_symbol="DOGEUSDT",
        http_timeout_seconds=20.0,
        http_retries=2,
    )

    async def _run() -> None:
        client = LBankClient(settings)
        try:
            await client.sync_time()
            assert abs(client._time_offset_ms) < 60_000

            instrument = await client.get_instrument("DOGEUSDT")
            assert instrument.symbol == "DOGEUSDT"
            assert instrument.price_tick > 0
            assert instrument.volume_tick > 0
            assert instrument.min_order_cost >= 0

            snapshot = await client.get_market_snapshot("DOGEUSDT", depth=5)
            assert snapshot.symbol == "DOGEUSDT"
            assert snapshot.asks
            assert snapshot.bids
            assert snapshot.best_ask is not None
            assert snapshot.best_bid is not None
            assert snapshot.best_ask >= snapshot.best_bid
        finally:
            await client.close()

    asyncio.run(_run())


def test_public_get_time_returns_numeric_data() -> None:
    response = httpx.get("https://lbkperp.lbank.com/cfd/openApi/v1/pub/getTime", timeout=20.0)
    response.raise_for_status()
    payload = response.json()
    assert payload.get("success") is True
    assert isinstance(payload.get("data"), (int, float))
