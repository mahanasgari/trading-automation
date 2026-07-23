from __future__ import annotations

from collections.abc import Mapping
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class SignalType(str, Enum):
    LONG_ENTRY = "LONG_ENTRY"
    LONG_EXIT = "LONG_EXIT"
    SHORT_ENTRY = "SHORT_ENTRY"
    SHORT_EXIT = "SHORT_EXIT"
    RE_ENTRY_LONG = "RE_ENTRY_LONG"
    RE_ENTRY_SHORT = "RE_ENTRY_SHORT"


class OrderType(str, Enum):
    MARKET = "MARKET"
    LIMIT = "LIMIT"


class PositionSide(str, Enum):
    FLAT = "FLAT"
    LONG = "LONG"
    SHORT = "SHORT"


class TradingAction(str, Enum):
    NO_ACTION = "NO_ACTION"
    OPEN_LONG = "OPEN_LONG"
    OPEN_SHORT = "OPEN_SHORT"
    CLOSE_LONG = "CLOSE_LONG"
    CLOSE_SHORT = "CLOSE_SHORT"
    REVERSE_TO_LONG = "REVERSE_TO_LONG"
    REVERSE_TO_SHORT = "REVERSE_TO_SHORT"


class SignalContract(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    strategy: str
    signal: SignalType
    symbol: str = "DOGEUSDT"
    timeframe: str = "5m"
    price: float = Field(gt=0)
    timestamp_ms: int
    nonce: str = Field(min_length=1, max_length=128)
    order_type: OrderType = OrderType.MARKET
    slippage_tolerance: float = Field(default=0.002, ge=0.0, le=1.0)
    signature: str

    @model_validator(mode="before")
    @classmethod
    def _normalize_timestamp_field(cls, value: Any) -> Any:
        if isinstance(value, dict) and "timestamp_ms" not in value and "timestamp" in value:
            normalized = dict(value)
            normalized["timestamp_ms"] = normalized["timestamp"]
            return normalized
        return value

    @field_validator("strategy", "symbol", "timeframe", "nonce", mode="before")
    @classmethod
    def _strip_text(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("symbol")
    @classmethod
    def _upper_symbol(cls, value: str) -> str:
        return value.upper()

    @field_validator("timeframe")
    @classmethod
    def _normalize_timeframe(cls, value: str) -> str:
        return value.lower()

    def signing_payload(self) -> dict[str, Any]:
        return self.model_dump(mode="json", exclude={"signature"})

    def to_repository_payload(self) -> dict[str, Any]:
        return self.model_dump(mode="json")


class InstrumentSpec(BaseModel):
    model_config = ConfigDict(extra="ignore")

    symbol: str
    base_currency: str | None = None
    clear_currency: str | None = None
    price_currency: str | None = None
    default_leverage: int = 1
    max_order_volume: float | None = None
    min_order_cost: float = 0.0
    min_order_volume: float = 0.0
    price_tick: float = 0.0
    price_limit_lower_value: float | None = None
    price_limit_upper_value: float | None = None
    volume_multiple: float = 1.0
    volume_tick: float = 0.0


class MarketDepthLevel(BaseModel):
    model_config = ConfigDict(extra="ignore")

    price: float
    volume: float
    orders: int | None = None


class MarketDepthSnapshot(BaseModel):
    model_config = ConfigDict(extra="ignore")

    symbol: str
    asks: list[MarketDepthLevel] = Field(default_factory=list)
    bids: list[MarketDepthLevel] = Field(default_factory=list)
    last_price: float | None = None
    marked_price: float | None = None
    timestamp_ms: int | None = None

    @property
    def best_ask(self) -> float | None:
        if not self.asks:
            return None
        return min(level.price for level in self.asks)

    @property
    def best_bid(self) -> float | None:
        if not self.bids:
            return None
        return max(level.price for level in self.bids)

    @property
    def reference_price(self) -> float | None:
        return self.marked_price or self.last_price or self.best_bid or self.best_ask


class PositionSnapshot(BaseModel):
    model_config = ConfigDict(extra="ignore")

    symbol: str
    side: PositionSide = PositionSide.FLAT
    quantity: float = 0.0
    entry_price: float | None = None
    mark_price: float | None = None
    leverage: int | None = None
    realized_pnl: float | None = None
    unrealized_pnl: float | None = None
    margin_mode: str | None = None
    position_mode: str | None = None
    raw: dict[str, Any] = Field(default_factory=dict)

    @property
    def is_flat(self) -> bool:
        return self.side == PositionSide.FLAT or abs(self.quantity) < 1e-12


class BalanceSnapshot(BaseModel):
    model_config = ConfigDict(extra="ignore")

    currency: str = "USDT"
    wallet_balance: float = 0.0
    available_balance: float = 0.0
    equity: float = 0.0
    unrealized_pnl: float = 0.0
    raw: dict[str, Any] = Field(default_factory=dict)


class OrderExecutionResult(BaseModel):
    model_config = ConfigDict(extra="ignore")

    success: bool
    status: str
    message: str | None = None
    order_id: str | None = None
    symbol: str
    side: PositionSide = PositionSide.FLAT
    quantity: float = 0.0
    execution_price: float | None = None
    reduce_only: bool = False
    raw: dict[str, Any] = Field(default_factory=dict)


class SignalGateResult(BaseModel):
    model_config = ConfigDict(extra="ignore")

    status: str
    message: str
    nonce: str
    queue_depth: int = 0
    reason: str | None = None


class TradeRecord(BaseModel):
    model_config = ConfigDict(extra="ignore")

    signal_nonce: str
    strategy: str
    signal: SignalType
    action: TradingAction
    symbol: str
    side: PositionSide
    quantity: float
    reference_price: float
    execution_price: float | None = None
    order_id: str | None = None
    status: str = "filled"
    pnl: float | None = None
    position_before: dict[str, Any] = Field(default_factory=dict)
    position_after: dict[str, Any] = Field(default_factory=dict)
    raw_response: dict[str, Any] = Field(default_factory=dict)
    created_at_ms: int = 0


class TradingOutcome(BaseModel):
    model_config = ConfigDict(extra="ignore")

    signal_nonce: str
    action: TradingAction
    status: str
    message: str
    executed: bool = False
    trade: TradeRecord | None = None
    position_before: dict[str, Any] = Field(default_factory=dict)
    position_after: dict[str, Any] = Field(default_factory=dict)


class QueuedSignal(BaseModel):
    model_config = ConfigDict(extra="ignore")

    signal: SignalContract
    received_at_ms: int
    raw_payload: dict[str, Any] = Field(default_factory=dict)


class TradingDecision(BaseModel):
    model_config = ConfigDict(extra="ignore")

    action: TradingAction
    reason: str
