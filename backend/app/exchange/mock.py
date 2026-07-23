from __future__ import annotations

from copy import deepcopy

from app.core.exceptions import ExchangeError
from app.core.time import utc_now_ms
from app.domain.models import (
    BalanceSnapshot,
    InstrumentSpec,
    MarketDepthLevel,
    MarketDepthSnapshot,
    OrderExecutionResult,
    PositionSide,
    PositionSnapshot,
)
from app.exchange.base import AbstractExchangeAdapter


def _default_instrument(symbol: str, leverage: int) -> InstrumentSpec:
    return InstrumentSpec(
        symbol=symbol,
        base_currency=symbol.replace("USDT", ""),
        clear_currency="USDT",
        price_currency="USDT",
        default_leverage=leverage,
        max_order_volume=1_000_000.0,
        min_order_cost=5.0,
        min_order_volume=1.0,
        price_tick=0.00001,
        volume_multiple=1.0,
        volume_tick=1.0,
    )


def _default_market(symbol: str, price: float) -> MarketDepthSnapshot:
    bids = [MarketDepthLevel(price=round(price - (0.00001 * (i + 1)), 5), volume=100_000.0) for i in range(5)]
    asks = [MarketDepthLevel(price=round(price + (0.00001 * (i + 1)), 5), volume=100_000.0) for i in range(5)]
    return MarketDepthSnapshot(
        symbol=symbol,
        bids=bids,
        asks=asks,
        last_price=price,
        marked_price=price,
        timestamp_ms=utc_now_ms(),
    )


class MockExchangeAdapter(AbstractExchangeAdapter):
    def __init__(
        self,
        *,
        trading_symbol: str,
        leverage: int,
        margin_mode: str,
        position_mode: str,
        initial_balance: float = 1_000.0,
        default_price: float = 0.18231,
    ) -> None:
        self.trading_symbol = trading_symbol
        self.margin_mode = margin_mode
        self.position_mode = position_mode
        self._order_seq = 0
        self._wallet_balance = initial_balance
        self._available_balance = initial_balance
        self._locked_margin: dict[str, float] = {trading_symbol: 0.0}
        self._instrument_by_symbol: dict[str, InstrumentSpec] = {
            trading_symbol: _default_instrument(trading_symbol, leverage)
        }
        self._market_by_symbol: dict[str, MarketDepthSnapshot] = {
            trading_symbol: _default_market(trading_symbol, default_price)
        }
        self._position_by_symbol: dict[str, PositionSnapshot] = {
            trading_symbol: PositionSnapshot(symbol=trading_symbol, side=PositionSide.FLAT, quantity=0.0)
        }

    def seed_market_snapshot(self, snapshot: MarketDepthSnapshot) -> None:
        self._market_by_symbol[snapshot.symbol] = snapshot.model_copy(deep=True)

    def seed_instrument(self, instrument: InstrumentSpec) -> None:
        self._instrument_by_symbol[instrument.symbol] = instrument.model_copy(deep=True)

    def seed_position(self, position: PositionSnapshot) -> None:
        symbol = position.symbol
        self._position_by_symbol[symbol] = position.model_copy(deep=True)
        instrument = self._instrument_by_symbol.get(symbol) or _default_instrument(symbol, position.leverage or 1)
        if position.is_flat or position.entry_price is None or position.quantity <= 0:
            self._locked_margin[symbol] = 0.0
            self._available_balance = self._wallet_balance
            return
        leverage = position.leverage or instrument.default_leverage or 1
        margin = abs(position.quantity) * float(position.entry_price) * instrument.volume_multiple / leverage
        self._locked_margin[symbol] = margin
        self._available_balance = self._wallet_balance - margin

    def set_last_price(self, symbol: str, price: float) -> None:
        self._market_by_symbol[symbol] = _default_market(symbol, price)

    async def warmup(self) -> None:
        return None

    async def close(self) -> None:
        return None

    async def get_instrument(self, symbol: str) -> InstrumentSpec:
        instrument = self._instrument_by_symbol.get(symbol)
        if instrument is None:
            instrument = _default_instrument(symbol, self._instrument_by_symbol[self.trading_symbol].default_leverage)
            self._instrument_by_symbol[symbol] = instrument
        return instrument.model_copy(deep=True)

    async def get_market_snapshot(self, symbol: str, depth: int = 5) -> MarketDepthSnapshot:
        snapshot = self._market_by_symbol.get(symbol)
        if snapshot is None:
            instrument = self._instrument_by_symbol.get(symbol) or _default_instrument(symbol, 1)
            price = self._market_by_symbol[self.trading_symbol].reference_price or 0.0
            snapshot = _default_market(symbol, price)
            self._market_by_symbol[symbol] = snapshot
            self._instrument_by_symbol[symbol] = instrument
        return MarketDepthSnapshot(
            symbol=snapshot.symbol,
            asks=deepcopy(snapshot.asks[:depth]),
            bids=deepcopy(snapshot.bids[:depth]),
            last_price=snapshot.last_price,
            marked_price=snapshot.marked_price,
            timestamp_ms=utc_now_ms(),
        )

    async def get_position(self, symbol: str) -> PositionSnapshot:
        position = self._position_by_symbol.get(symbol)
        if position is None:
            position = PositionSnapshot(symbol=symbol, side=PositionSide.FLAT, quantity=0.0)
            self._position_by_symbol[symbol] = position
        return position.model_copy(deep=True)

    async def get_balance(self) -> BalanceSnapshot:
        symbol = self.trading_symbol
        instrument = await self.get_instrument(symbol)
        position = self._position_by_symbol.get(symbol)
        market = self._market_by_symbol.get(symbol) or _default_market(symbol, 0.0)
        unrealized = 0.0
        if position and not position.is_flat and position.entry_price is not None:
            mark = market.reference_price or position.entry_price
            if position.side == PositionSide.LONG:
                unrealized = (mark - position.entry_price) * position.quantity * instrument.volume_multiple
            elif position.side == PositionSide.SHORT:
                unrealized = (position.entry_price - mark) * position.quantity * instrument.volume_multiple
        equity = self._wallet_balance + unrealized
        return BalanceSnapshot(
            currency="USDT",
            wallet_balance=self._wallet_balance,
            available_balance=self._available_balance,
            equity=equity,
            unrealized_pnl=unrealized,
            raw={
                "locked_margin": self._locked_margin.get(symbol, 0.0),
                "position_mode": self.position_mode,
                "margin_mode": self.margin_mode,
            },
        )

    async def set_leverage(self, symbol: str, leverage: int) -> None:
        instrument = self._instrument_by_symbol.get(symbol)
        if instrument is None:
            instrument = _default_instrument(symbol, leverage)
        self._instrument_by_symbol[symbol] = instrument.model_copy(update={"default_leverage": leverage}, deep=True)

    async def set_margin_mode(self, symbol: str, margin_mode: str) -> None:
        self.margin_mode = margin_mode.upper()
        position = self._position_by_symbol.get(symbol)
        if position is not None:
            self._position_by_symbol[symbol] = position.model_copy(update={"margin_mode": self.margin_mode}, deep=True)

    def _next_order_id(self, prefix: str) -> str:
        self._order_seq += 1
        return f"mock-{prefix}-{self._order_seq:06d}"

    def _reference_price(self, symbol: str) -> float:
        snapshot = self._market_by_symbol.get(symbol)
        if snapshot is None:
            raise ExchangeError(f"missing market snapshot for {symbol}")
        price = snapshot.reference_price
        if price is None or price <= 0:
            raise ExchangeError(f"missing reference price for {symbol}")
        return price

    async def open_long(
        self,
        symbol: str,
        quantity: float,
        reference_price: float | None = None,
        *,
        stop_loss_price: float | None = None,
        take_profit_price: float | None = None,
    ) -> OrderExecutionResult:
        if quantity <= 0:
            raise ExchangeError("quantity must be positive")
        position = await self.get_position(symbol)
        if not position.is_flat:
            raise ExchangeError("position must be flat before opening a long")
        instrument = await self.get_instrument(symbol)
        snapshot = await self.get_market_snapshot(symbol)
        price = reference_price or snapshot.best_ask or snapshot.reference_price or self._reference_price(symbol)
        leverage = instrument.default_leverage or 1
        margin = quantity * price * instrument.volume_multiple / leverage
        if margin > self._available_balance + 1e-12:
            raise ExchangeError("insufficient available balance")

        self._wallet_balance = self._wallet_balance
        self._available_balance -= margin
        self._locked_margin[symbol] = margin
        self._position_by_symbol[symbol] = PositionSnapshot(
            symbol=symbol,
            side=PositionSide.LONG,
            quantity=quantity,
            entry_price=price,
            mark_price=price,
            leverage=leverage,
            margin_mode=self.margin_mode,
            position_mode=self.position_mode,
            raw={"source": "mock", "opened_at_ms": utc_now_ms()},
        )
        order_id = self._next_order_id("long")
        return OrderExecutionResult(
            success=True,
            status="filled",
            order_id=order_id,
            symbol=symbol,
            side=PositionSide.LONG,
            quantity=quantity,
            execution_price=price,
            reduce_only=False,
            raw={
                "order_id": order_id,
                "margin_used": margin,
                "stop_loss_price": stop_loss_price,
                "take_profit_price": take_profit_price,
            },
        )

    async def open_short(
        self,
        symbol: str,
        quantity: float,
        reference_price: float | None = None,
        *,
        stop_loss_price: float | None = None,
        take_profit_price: float | None = None,
    ) -> OrderExecutionResult:
        if quantity <= 0:
            raise ExchangeError("quantity must be positive")
        position = await self.get_position(symbol)
        if not position.is_flat:
            raise ExchangeError("position must be flat before opening a short")
        instrument = await self.get_instrument(symbol)
        snapshot = await self.get_market_snapshot(symbol)
        price = reference_price or snapshot.best_bid or snapshot.reference_price or self._reference_price(symbol)
        leverage = instrument.default_leverage or 1
        margin = quantity * price * instrument.volume_multiple / leverage
        if margin > self._available_balance + 1e-12:
            raise ExchangeError("insufficient available balance")

        self._available_balance -= margin
        self._locked_margin[symbol] = margin
        self._position_by_symbol[symbol] = PositionSnapshot(
            symbol=symbol,
            side=PositionSide.SHORT,
            quantity=quantity,
            entry_price=price,
            mark_price=price,
            leverage=leverage,
            margin_mode=self.margin_mode,
            position_mode=self.position_mode,
            raw={"source": "mock", "opened_at_ms": utc_now_ms()},
        )
        order_id = self._next_order_id("short")
        return OrderExecutionResult(
            success=True,
            status="filled",
            order_id=order_id,
            symbol=symbol,
            side=PositionSide.SHORT,
            quantity=quantity,
            execution_price=price,
            reduce_only=False,
            raw={
                "order_id": order_id,
                "margin_used": margin,
                "stop_loss_price": stop_loss_price,
                "take_profit_price": take_profit_price,
            },
        )

    async def close_position(self, symbol: str, reference_price: float | None = None) -> OrderExecutionResult:
        position = await self.get_position(symbol)
        if position.is_flat:
            return OrderExecutionResult(
                success=False,
                status="noop",
                message="No position to close",
                order_id=None,
                symbol=symbol,
                side=PositionSide.FLAT,
                quantity=0.0,
                execution_price=None,
                reduce_only=True,
                raw={"reason": "flat"},
            )

        instrument = await self.get_instrument(symbol)
        snapshot = await self.get_market_snapshot(symbol)
        exit_price = reference_price
        if exit_price is None:
            exit_price = snapshot.best_bid if position.side == PositionSide.LONG else snapshot.best_ask
        if exit_price is None:
            exit_price = snapshot.reference_price or self._reference_price(symbol)

        margin = self._locked_margin.get(symbol, 0.0)
        pnl = 0.0
        if position.entry_price is not None:
            if position.side == PositionSide.LONG:
                pnl = (exit_price - position.entry_price) * position.quantity * instrument.volume_multiple
            elif position.side == PositionSide.SHORT:
                pnl = (position.entry_price - exit_price) * position.quantity * instrument.volume_multiple

        self._wallet_balance += margin + pnl
        self._available_balance = self._wallet_balance
        self._locked_margin[symbol] = 0.0
        self._position_by_symbol[symbol] = PositionSnapshot(symbol=symbol, side=PositionSide.FLAT, quantity=0.0)
        order_id = self._next_order_id("close")
        return OrderExecutionResult(
            success=True,
            status="filled",
            order_id=order_id,
            symbol=symbol,
            side=PositionSide.FLAT,
            quantity=position.quantity,
            execution_price=exit_price,
            reduce_only=True,
            raw={"order_id": order_id, "closed_side": position.side.value, "pnl": pnl},
        )
