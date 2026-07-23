from __future__ import annotations

import logging
from typing import Any

from app.core.config import Settings
from app.core.exceptions import ExchangeError, OrderSizingError, PositionSyncError
from app.core.math import relative_difference
from app.core.time import utc_now_ms
from app.domain.models import (
    OrderExecutionResult,
    PositionSide,
    PositionSnapshot,
    SignalContract,
    TradeRecord,
    TradingAction,
    TradingOutcome,
)
from app.domain.state_machine import determine_trading_action
from app.exchange.base import AbstractExchangeAdapter
from app.repositories.sqlite import SQLiteRepository
from app.services.brackets import ActiveBracket, BracketManager
from app.services.order_preview import build_pre_order_detail
from app.services.position_service import PositionService
from app.services.sizing import bracket_prices, calculate_contract_quantity, notional_from_balance_pct

logger = logging.getLogger(__name__)


class TradingEngine:
    def __init__(
        self,
        settings: Settings,
        exchange: AbstractExchangeAdapter,
        position_service: PositionService,
        repository: SQLiteRepository,
        notifier: Any | None = None,
        brackets: BracketManager | None = None,
    ) -> None:
        self.settings = settings
        self.exchange = exchange
        self.position_service = position_service
        self.repository = repository
        self.notifier = notifier
        self.brackets = brackets or BracketManager()

    def _direction_price(self, current_side: PositionSide, action: TradingAction, snapshot_bid: float | None, snapshot_ask: float | None) -> float | None:
        if action in {TradingAction.OPEN_LONG, TradingAction.REVERSE_TO_LONG}:
            return snapshot_ask
        if action in {TradingAction.OPEN_SHORT, TradingAction.REVERSE_TO_SHORT}:
            return snapshot_bid
        if action == TradingAction.CLOSE_LONG:
            return snapshot_bid
        if action == TradingAction.CLOSE_SHORT:
            return snapshot_ask
        if current_side == PositionSide.LONG:
            return snapshot_bid
        if current_side == PositionSide.SHORT:
            return snapshot_ask
        return snapshot_ask or snapshot_bid

    def _position_to_dict(self, position: PositionSnapshot | None) -> dict[str, Any]:
        return {} if position is None else position.model_dump(mode="json")

    def _build_trade_record(
        self,
        *,
        signal: SignalContract,
        action: TradingAction,
        position_before: PositionSnapshot,
        position_after: PositionSnapshot,
        side: PositionSide,
        quantity: float,
        reference_price: float,
        execution_price: float | None,
        order_id: str | None,
        status: str,
        pnl: float | None,
        raw_response: dict[str, Any],
    ) -> TradeRecord:
        return TradeRecord(
            signal_nonce=signal.nonce,
            strategy=signal.strategy,
            signal=signal.signal,
            action=action,
            symbol=signal.symbol,
            side=side,
            quantity=quantity,
            reference_price=reference_price,
            execution_price=execution_price,
            order_id=order_id,
            status=status,
            pnl=pnl,
            position_before=self._position_to_dict(position_before),
            position_after=self._position_to_dict(position_after),
            raw_response=raw_response,
            created_at_ms=utc_now_ms(),
        )

    async def _resolve_open_notional(self) -> float:
        if self.settings.order_size_mode == "fixed":
            return self.settings.order_size_usdt
        balance = await self.exchange.get_balance()
        try:
            return notional_from_balance_pct(balance.available_balance, self.settings.order_size_balance_pct)
        except OrderSizingError:
            if self.settings.order_size_usdt > 0:
                logger.warning(
                    "balance_pct sizing failed (available=%s); falling back to ORDER_SIZE_USDT=%s",
                    balance.available_balance,
                    self.settings.order_size_usdt,
                )
                return self.settings.order_size_usdt
            raise

    def _arm_bracket(
        self,
        *,
        symbol: str,
        side: PositionSide,
        entry_price: float,
        price_tick: float,
        signal_nonce: str,
    ) -> tuple[float, float]:
        stop_loss, take_profit = bracket_prices(
            side,
            entry_price,
            stop_loss_pct=self.settings.stop_loss_pct,
            take_profit_pct=self.settings.take_profit_pct,
            price_tick=price_tick,
        )
        self.brackets.set(
            ActiveBracket(
                symbol=symbol,
                side=side,
                entry_price=entry_price,
                stop_loss=stop_loss,
                take_profit=take_profit,
                signal_nonce=signal_nonce,
            )
        )
        return stop_loss, take_profit

    async def process_signal(self, signal: SignalContract) -> TradingOutcome:
        position_before = await self.position_service.refresh_position(signal.symbol)
        decision = determine_trading_action(position_before.side, signal.signal)
        if decision.action == TradingAction.NO_ACTION:
            return TradingOutcome(
                signal_nonce=signal.nonce,
                action=decision.action,
                status="ignored",
                message=decision.reason,
                executed=False,
                position_before=self._position_to_dict(position_before),
                position_after=self._position_to_dict(position_before),
            )

        instrument = await self.position_service.get_instrument(signal.symbol)
        snapshot = await self.position_service.get_market_snapshot(signal.symbol)
        reference_price = self._direction_price(position_before.side, decision.action, snapshot.best_bid, snapshot.best_ask)
        if reference_price is None or reference_price <= 0:
            raise ExchangeError("missing execution reference price")

        slippage_tolerance = signal.slippage_tolerance if signal.slippage_tolerance is not None else self.settings.slippage_tolerance
        if relative_difference(signal.price, reference_price) > slippage_tolerance:
            return TradingOutcome(
                signal_nonce=signal.nonce,
                action=decision.action,
                status="ignored",
                message="slippage_exceeded",
                executed=False,
                position_before=self._position_to_dict(position_before),
                position_after=self._position_to_dict(position_before),
            )

        open_actions = {
            TradingAction.OPEN_LONG,
            TradingAction.OPEN_SHORT,
            TradingAction.REVERSE_TO_LONG,
            TradingAction.REVERSE_TO_SHORT,
        }
        if decision.action in open_actions:
            notional = await self._resolve_open_notional()
            quantity = calculate_contract_quantity(notional, reference_price, instrument)
        else:
            notional = None
            quantity = position_before.quantity
            if quantity <= 0:
                raise PositionSyncError("position quantity is zero while attempting to close")

        balance_snap = await self.exchange.get_balance()
        pre_order = build_pre_order_detail(
            self.settings,
            signal,
            action=decision.action,
            reference_price=reference_price,
            available_balance=balance_snap.available_balance,
            instrument=instrument,
            position_qty=position_before.quantity,
        )
        if decision.action in open_actions and notional is not None:
            pre_order["quantity"] = quantity
            pre_order["notional_usdt"] = notional
        self.repository.merge_signal_payload(signal.nonce, {"pre_order": pre_order})
        self.repository.add_event(
            level="info",
            source="engine",
            message=f"Pre-order {decision.action.value}",
            payload={"nonce": signal.nonce, "pre_order": pre_order},
        )
        if self.notifier is not None:
            await self.notifier.notify_pre_order(pre_order, mode=self.settings.exchange_mode)

        # Closing or reversing clears any active bot-managed bracket first
        if decision.action in {
            TradingAction.CLOSE_LONG,
            TradingAction.CLOSE_SHORT,
            TradingAction.REVERSE_TO_LONG,
            TradingAction.REVERSE_TO_SHORT,
        }:
            self.brackets.clear()

        raw_responses: dict[str, Any] = {}
        pnl: float | None = None
        final_order: OrderExecutionResult | None = None
        final_side = PositionSide.FLAT
        bracket_meta: dict[str, float] | None = None

        async def _open(side: PositionSide) -> OrderExecutionResult:
            nonlocal bracket_meta
            entry = reference_price
            stop_loss, take_profit = bracket_prices(
                side,
                entry,
                stop_loss_pct=self.settings.stop_loss_pct,
                take_profit_pct=self.settings.take_profit_pct,
                price_tick=instrument.price_tick,
            )
            bracket_meta = {"stop_loss": stop_loss, "take_profit": take_profit, "entry": entry}
            if side == PositionSide.LONG:
                return await self.exchange.open_long(
                    signal.symbol,
                    quantity,
                    reference_price=reference_price,
                    stop_loss_price=stop_loss,
                    take_profit_price=take_profit,
                )
            return await self.exchange.open_short(
                signal.symbol,
                quantity,
                reference_price=reference_price,
                stop_loss_price=stop_loss,
                take_profit_price=take_profit,
            )

        if decision.action == TradingAction.OPEN_LONG:
            final_order = await _open(PositionSide.LONG)
            if not final_order.success:
                raise ExchangeError(final_order.message or "failed to open long")
            final_side = PositionSide.LONG
        elif decision.action == TradingAction.OPEN_SHORT:
            final_order = await _open(PositionSide.SHORT)
            if not final_order.success:
                raise ExchangeError(final_order.message or "failed to open short")
            final_side = PositionSide.SHORT
        elif decision.action == TradingAction.CLOSE_LONG:
            final_order = await self.exchange.close_position(signal.symbol, reference_price=reference_price)
            if not final_order.success:
                raise PositionSyncError(final_order.message or "failed to close long")
            final_side = PositionSide.FLAT
        elif decision.action == TradingAction.CLOSE_SHORT:
            final_order = await self.exchange.close_position(signal.symbol, reference_price=reference_price)
            if not final_order.success:
                raise PositionSyncError(final_order.message or "failed to close short")
            final_side = PositionSide.FLAT
        elif decision.action == TradingAction.REVERSE_TO_LONG:
            close_result = await self.exchange.close_position(signal.symbol, reference_price=reference_price)
            if not close_result.success:
                raise PositionSyncError(close_result.message or "failed to close short before reversing")
            raw_responses["close"] = close_result.model_dump(mode="json")
            post_close = await self.position_service.refresh_position(signal.symbol)
            if not post_close.is_flat:
                raise PositionSyncError("position did not flatten before opening long")
            open_result = await _open(PositionSide.LONG)
            if not open_result.success:
                logger.error(
                    "Reverse to long failed after close nonce=%s; position left FLAT — manual recovery may be required",
                    signal.nonce,
                )
                raise ExchangeError(
                    f"RECOVERY_NEEDED: closed short but failed to open long ({open_result.message or open_result.status})"
                )
            raw_responses["open"] = open_result.model_dump(mode="json")
            final_order = open_result
            final_side = PositionSide.LONG
        elif decision.action == TradingAction.REVERSE_TO_SHORT:
            close_result = await self.exchange.close_position(signal.symbol, reference_price=reference_price)
            if not close_result.success:
                raise PositionSyncError(close_result.message or "failed to close long before reversing")
            raw_responses["close"] = close_result.model_dump(mode="json")
            post_close = await self.position_service.refresh_position(signal.symbol)
            if not post_close.is_flat:
                raise PositionSyncError("position did not flatten before opening short")
            open_result = await _open(PositionSide.SHORT)
            if not open_result.success:
                logger.error(
                    "Reverse to short failed after close nonce=%s; position left FLAT — manual recovery may be required",
                    signal.nonce,
                )
                raise ExchangeError(
                    f"RECOVERY_NEEDED: closed long but failed to open short ({open_result.message or open_result.status})"
                )
            raw_responses["open"] = open_result.model_dump(mode="json")
            final_order = open_result
            final_side = PositionSide.SHORT
        else:
            return TradingOutcome(
                signal_nonce=signal.nonce,
                action=decision.action,
                status="ignored",
                message=decision.reason,
                executed=False,
                position_before=self._position_to_dict(position_before),
                position_after=self._position_to_dict(position_before),
            )

        position_after = await self.position_service.refresh_position(signal.symbol)
        if decision.action in {TradingAction.CLOSE_LONG, TradingAction.CLOSE_SHORT} and not position_after.is_flat:
            raise PositionSyncError("position did not flatten after close")
        if decision.action == TradingAction.OPEN_LONG and position_after.side != PositionSide.LONG:
            raise PositionSyncError("position did not sync to long after open")
        if decision.action == TradingAction.OPEN_SHORT and position_after.side != PositionSide.SHORT:
            raise PositionSyncError("position did not sync to short after open")
        if decision.action == TradingAction.REVERSE_TO_LONG and position_after.side != PositionSide.LONG:
            raise PositionSyncError("position did not sync to long after reverse")
        if decision.action == TradingAction.REVERSE_TO_SHORT and position_after.side != PositionSide.SHORT:
            raise PositionSyncError("position did not sync to short after reverse")

        if final_side in {PositionSide.LONG, PositionSide.SHORT} and bracket_meta is not None:
            entry = float(final_order.execution_price or bracket_meta["entry"]) if final_order else bracket_meta["entry"]
            stop_loss, take_profit = self._arm_bracket(
                symbol=signal.symbol,
                side=final_side,
                entry_price=entry,
                price_tick=instrument.price_tick,
                signal_nonce=signal.nonce,
            )
            bracket_meta = {"stop_loss": stop_loss, "take_profit": take_profit, "entry": entry}

        filled_detail = {
            "stage": "filled",
            "action": decision.action.value,
            "symbol": signal.symbol,
            "side": final_side.value,
            "quantity": quantity,
            "reference_price": reference_price,
            "execution_price": final_order.execution_price if final_order else None,
            "order_id": final_order.order_id if final_order else None,
            "status": final_order.status if final_order else "filled",
            "leverage": self.settings.leverage,
            "margin_mode": self.settings.margin_mode,
            "order_type": "MARKET",
            "exchange_mode": self.settings.exchange_mode,
            "stop_loss": (bracket_meta or {}).get("stop_loss"),
            "take_profit": (bracket_meta or {}).get("take_profit"),
            "nonce": signal.nonce,
        }
        self.repository.merge_signal_payload(signal.nonce, {"filled_order": filled_detail})

        if final_order is not None and final_order.raw.get("pnl") is not None:
            try:
                pnl = float(final_order.raw["pnl"])
            except (TypeError, ValueError):
                pnl = None
        trade_raw = {**raw_responses, "final": final_order.model_dump(mode="json") if final_order else {}}
        if bracket_meta:
            trade_raw["bracket"] = bracket_meta
        trade = self._build_trade_record(
            signal=signal,
            action=decision.action,
            position_before=position_before,
            position_after=position_after,
            side=final_side,
            quantity=quantity,
            reference_price=reference_price,
            execution_price=final_order.execution_price if final_order else None,
            order_id=final_order.order_id if final_order else None,
            status=final_order.status if final_order else "filled",
            pnl=pnl,
            raw_response=trade_raw,
        )
        self.repository.save_trade(trade)
        self.repository.add_event(
            level="info",
            source="engine",
            message=f"Trade {trade.action.value} {trade.symbol}",
            payload={
                "nonce": trade.signal_nonce,
                "action": trade.action.value,
                "order_id": trade.order_id,
                "quantity": trade.quantity,
                "status": trade.status,
                "bracket": bracket_meta,
            },
        )

        logger.info(
            "Processed signal nonce=%s action=%s status=%s order_id=%s bracket=%s",
            signal.nonce,
            decision.action.value,
            trade.status,
            trade.order_id,
            bracket_meta,
        )

        if self.notifier is not None:
            await self.notifier.notify_trade(trade, mode=self.settings.exchange_mode)

        return TradingOutcome(
            signal_nonce=signal.nonce,
            action=decision.action,
            status="processed",
            message=decision.reason,
            executed=True,
            trade=trade,
            position_before=self._position_to_dict(position_before),
            position_after=self._position_to_dict(position_after),
        )
