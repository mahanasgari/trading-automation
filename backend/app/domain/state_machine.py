from __future__ import annotations

from app.domain.models import PositionSide, SignalType, TradingAction, TradingDecision


def determine_trading_action(position_side: PositionSide, signal: SignalType) -> TradingDecision:
    if position_side == PositionSide.FLAT:
        if signal in {SignalType.LONG_ENTRY, SignalType.RE_ENTRY_LONG}:
            return TradingDecision(action=TradingAction.OPEN_LONG, reason="flat_to_long")
        if signal in {SignalType.SHORT_ENTRY, SignalType.RE_ENTRY_SHORT}:
            return TradingDecision(action=TradingAction.OPEN_SHORT, reason="flat_to_short")
        return TradingDecision(action=TradingAction.NO_ACTION, reason="flat_noop")

    if position_side == PositionSide.LONG:
        if signal == SignalType.LONG_EXIT:
            return TradingDecision(action=TradingAction.CLOSE_LONG, reason="long_exit")
        if signal in {SignalType.SHORT_ENTRY, SignalType.RE_ENTRY_SHORT}:
            return TradingDecision(action=TradingAction.REVERSE_TO_SHORT, reason="long_reverse_to_short")
        return TradingDecision(action=TradingAction.NO_ACTION, reason="long_noop")

    if position_side == PositionSide.SHORT:
        if signal == SignalType.SHORT_EXIT:
            return TradingDecision(action=TradingAction.CLOSE_SHORT, reason="short_exit")
        if signal in {SignalType.LONG_ENTRY, SignalType.RE_ENTRY_LONG}:
            return TradingDecision(action=TradingAction.REVERSE_TO_LONG, reason="short_reverse_to_long")
        return TradingDecision(action=TradingAction.NO_ACTION, reason="short_noop")

    return TradingDecision(action=TradingAction.NO_ACTION, reason="unknown_position_noop")
