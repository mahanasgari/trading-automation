from __future__ import annotations

from app.core.time import utc_now_ms
from app.domain.models import BalanceSnapshot, InstrumentSpec, MarketDepthSnapshot, PositionSide, PositionSnapshot
from app.exchange.base import AbstractExchangeAdapter


class PositionService:
    def __init__(self, exchange: AbstractExchangeAdapter) -> None:
        self.exchange = exchange
        self.last_sync_at_ms: int | None = None
        self._cache: dict[str, PositionSnapshot] = {}

    async def refresh_position(self, symbol: str) -> PositionSnapshot:
        position = await self.exchange.get_position(symbol)
        self._cache[symbol] = position
        self.last_sync_at_ms = utc_now_ms()
        return position

    async def get_position(self, symbol: str, *, refresh: bool = True) -> PositionSnapshot:
        if refresh or symbol not in self._cache:
            return await self.refresh_position(symbol)
        return self._cache[symbol].model_copy(deep=True)

    async def get_position_side(self, symbol: str, *, refresh: bool = True) -> PositionSide:
        return (await self.get_position(symbol, refresh=refresh)).side

    async def get_balance(self) -> BalanceSnapshot:
        return await self.exchange.get_balance()

    async def get_instrument(self, symbol: str) -> InstrumentSpec:
        return await self.exchange.get_instrument(symbol)

    async def get_market_snapshot(self, symbol: str, depth: int = 5) -> MarketDepthSnapshot:
        return await self.exchange.get_market_snapshot(symbol, depth=depth)

