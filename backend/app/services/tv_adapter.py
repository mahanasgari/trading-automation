from __future__ import annotations

import hashlib
import re
import uuid
from typing import Any

from pydantic import BaseModel, ConfigDict, field_validator

from app.core.config import Settings
from app.core.security import sign_webhook_payload
from app.core.time import utc_now_ms
from app.domain.models import OrderType, SignalContract, SignalType


_SUFFIX_RE = re.compile(r"\.(P|PERP|PERPETUAL)$", re.IGNORECASE)


class TradingViewAlert(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    ticker: str
    action: str
    position: str = ""
    size: str | float | None = None
    price: float | str
    comment: str = ""

    @field_validator("ticker", "action", "position", "comment", mode="before")
    @classmethod
    def _strip(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("price", mode="before")
    @classmethod
    def _parse_price(cls, value: Any) -> float:
        return float(value)


def normalize_symbol(ticker: str) -> str:
    symbol = ticker.strip().upper().replace("/", "").replace("-", "").replace("_", "")
    symbol = _SUFFIX_RE.sub("", symbol)
    if symbol.endswith("PERP"):
        symbol = symbol[:-4]
    return symbol


def map_tv_to_signal_type(*, action: str, position: str) -> SignalType:
    """Map TradingView strategy alert fields to internal signal types.

    TradingView typically reports `position` as the market position *after* the order.
    """
    act = action.strip().lower()
    pos = position.strip().lower()

    if pos in {"long"}:
        return SignalType.LONG_ENTRY
    if pos in {"short"}:
        return SignalType.SHORT_ENTRY
    if pos in {"flat", "none", ""}:
        if act in {"sell"}:
            return SignalType.LONG_EXIT
        if act in {"buy"}:
            return SignalType.SHORT_EXIT

    if act in {"buy", "long"}:
        return SignalType.LONG_ENTRY
    if act in {"sell", "short"}:
        return SignalType.SHORT_ENTRY

    raise ValueError(f"unsupported TradingView action/position: action={action!r} position={position!r}")


def tradingview_to_signal_contract(alert: TradingViewAlert, settings: Settings) -> SignalContract:
    symbol = normalize_symbol(alert.ticker)
    signal_type = map_tv_to_signal_type(action=alert.action, position=alert.position)
    timestamp_ms = utc_now_ms()
    raw = f"{symbol}|{alert.action}|{alert.position}|{alert.price}|{alert.comment}|{timestamp_ms}|{uuid.uuid4().hex}"
    nonce = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]

    payload = {
        "strategy": settings.strategy_name,
        "signal": signal_type.value,
        "symbol": symbol,
        "timeframe": settings.timeframe,
        "price": float(alert.price),
        "timestamp_ms": timestamp_ms,
        "nonce": nonce,
        "order_type": OrderType.MARKET.value,
        "slippage_tolerance": settings.slippage_tolerance,
    }
    signature = sign_webhook_payload(payload, settings.webhook_secret)
    return SignalContract(**payload, signature=signature)


def is_tradingview_payload(body: dict[str, Any]) -> bool:
    return "ticker" in body and "action" in body and "price" in body and "signature" not in body
