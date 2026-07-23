from __future__ import annotations

from abc import ABC, abstractmethod

from app.domain.models import BalanceSnapshot, InstrumentSpec, MarketDepthSnapshot, OrderExecutionResult, PositionSnapshot


class AbstractExchangeAdapter(ABC):
    @abstractmethod
    async def warmup(self) -> None: ...

    @abstractmethod
    async def close(self) -> None: ...

    @abstractmethod
    async def get_instrument(self, symbol: str) -> InstrumentSpec: ...

    @abstractmethod
    async def get_market_snapshot(self, symbol: str, depth: int = 5) -> MarketDepthSnapshot: ...

    @abstractmethod
    async def get_position(self, symbol: str) -> PositionSnapshot: ...

    @abstractmethod
    async def get_balance(self) -> BalanceSnapshot: ...

    @abstractmethod
    async def set_leverage(self, symbol: str, leverage: int) -> None: ...

    @abstractmethod
    async def set_margin_mode(self, symbol: str, margin_mode: str) -> None: ...

    @abstractmethod
    async def open_long(
        self,
        symbol: str,
        quantity: float,
        reference_price: float | None = None,
        *,
        stop_loss_price: float | None = None,
        take_profit_price: float | None = None,
    ) -> OrderExecutionResult: ...

    @abstractmethod
    async def open_short(
        self,
        symbol: str,
        quantity: float,
        reference_price: float | None = None,
        *,
        stop_loss_price: float | None = None,
        take_profit_price: float | None = None,
    ) -> OrderExecutionResult: ...

    @abstractmethod
    async def close_position(self, symbol: str, reference_price: float | None = None) -> OrderExecutionResult: ...
