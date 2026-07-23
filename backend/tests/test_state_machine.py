from __future__ import annotations

import pytest

from app.domain.models import PositionSide, SignalType, TradingAction
from app.domain.state_machine import determine_trading_action


@pytest.mark.parametrize(
    ("position_side", "signal", "expected"),
    [
        (PositionSide.FLAT, SignalType.LONG_ENTRY, TradingAction.OPEN_LONG),
        (PositionSide.FLAT, SignalType.SHORT_ENTRY, TradingAction.OPEN_SHORT),
        (PositionSide.LONG, SignalType.LONG_EXIT, TradingAction.CLOSE_LONG),
        (PositionSide.LONG, SignalType.SHORT_ENTRY, TradingAction.REVERSE_TO_SHORT),
        (PositionSide.SHORT, SignalType.SHORT_EXIT, TradingAction.CLOSE_SHORT),
        (PositionSide.SHORT, SignalType.LONG_ENTRY, TradingAction.REVERSE_TO_LONG),
    ],
)
def test_state_machine_transitions(position_side: PositionSide, signal: SignalType, expected: TradingAction) -> None:
    assert determine_trading_action(position_side, signal).action == expected


def test_state_machine_noop_when_position_and_signal_match() -> None:
    assert determine_trading_action(PositionSide.LONG, SignalType.LONG_ENTRY).action == TradingAction.NO_ACTION
    assert determine_trading_action(PositionSide.SHORT, SignalType.SHORT_ENTRY).action == TradingAction.NO_ACTION

