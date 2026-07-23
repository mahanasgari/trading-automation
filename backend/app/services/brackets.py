from __future__ import annotations

from dataclasses import dataclass

from app.domain.models import PositionSide


@dataclass
class ActiveBracket:
    symbol: str
    side: PositionSide
    entry_price: float
    stop_loss: float
    take_profit: float
    signal_nonce: str = ""


class BracketManager:
    """In-memory stop-loss / take-profit targets for the bot-side watcher."""

    def __init__(self) -> None:
        self._bracket: ActiveBracket | None = None

    @property
    def active(self) -> ActiveBracket | None:
        return self._bracket

    def set(self, bracket: ActiveBracket) -> None:
        self._bracket = bracket

    def clear(self) -> None:
        self._bracket = None
