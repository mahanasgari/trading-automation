from __future__ import annotations

import logging
from typing import Any

import httpx
from tenacity import AsyncRetrying, retry_if_exception_type, stop_after_attempt, wait_exponential

from app.core.config import Settings
from app.core.exceptions import ConfigurationError, ExchangeError, RetryableExchangeError
from app.core.security import generate_echostr, lbank_sign_hmac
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
from app.exchange.circuit_breaker import CircuitBreaker

logger = logging.getLogger(__name__)

_RETRYABLE_ERROR_CODES = {"10004", "10011", "10012", "10700"}
_FAILED_ORDER_STATUSES = {
    "rejected",
    "canceled",
    "cancelled",
    "failed",
    "expired",
    "error",
    "invalid",
}
_LONG_SIDE_TOKENS = {"LONG", "BUY", "0", "1", "NET_LONG", "LONG_ONLY"}
_SHORT_SIDE_TOKENS = {"SHORT", "SELL", "-1", "2", "NET_SHORT", "SHORT_ONLY"}


def _first_float(payload: dict[str, Any], keys: list[str]) -> float | None:
    for key in keys:
        value = payload.get(key)
        if value in (None, ""):
            continue
        try:
            return float(value)
        except (TypeError, ValueError):
            continue
    return None


def _first_str(payload: dict[str, Any], keys: list[str]) -> str | None:
    for key in keys:
        value = payload.get(key)
        if value in (None, ""):
            continue
        return str(value)
    return None


def _as_int(value: Any) -> int | None:
    if value in (None, ""):
        return None
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def _unwrap_payload(payload: Any) -> Any:
    if isinstance(payload, dict):
        for key in ("data", "result", "payload", "records"):
            nested = payload.get(key)
            if nested not in (None, ""):
                return nested
    return payload


def _as_list(payload: Any) -> list[dict[str, Any]]:
    payload = _unwrap_payload(payload)
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if isinstance(payload, dict):
        for key in ("list", "items", "contracts", "rows", "data"):
            candidate = payload.get(key)
            if isinstance(candidate, list):
                return [item for item in candidate if isinstance(item, dict)]
    return []


class LBankClient:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._breaker = CircuitBreaker(
            failure_threshold=5,
            recovery_timeout_seconds=30,
        )
        timeout = httpx.Timeout(settings.http_timeout_seconds)
        self._client = httpx.AsyncClient(base_url=settings.lbank_base_url, timeout=timeout)
        self._time_offset_ms = 0

    async def close(self) -> None:
        await self._client.aclose()

    def _timestamp_ms(self) -> int:
        return utc_now_ms() + self._time_offset_ms

    async def _request_raw(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
        auth: bool = False,
    ) -> Any:
        request_params = dict(params or {})
        request_json = dict(json_body or {})
        headers: dict[str, str] = {}

        if auth:
            if not self.settings.lbank_api_key or not self.settings.lbank_api_secret:
                raise ConfigurationError("LBank API credentials are required for live exchange mode")
            payload = {**request_params, **request_json}
            payload.setdefault("api_key", self.settings.lbank_api_key)
            payload.setdefault("productGroup", self.settings.lbank_product_group)
            payload.setdefault("signature_method", "HmacSHA256")
            payload.setdefault("timestamp", self._timestamp_ms())
            payload.setdefault("echostr", generate_echostr())
            payload["sign"] = lbank_sign_hmac(payload, self.settings.lbank_api_secret)
            headers = {
                "timestamp": str(payload["timestamp"]),
                "signature_method": str(payload["signature_method"]),
                "echostr": str(payload["echostr"]),
            }
            if method.upper() == "GET":
                request_params = payload
                request_json = {}
            else:
                request_json = payload
                request_params = {}

        try:
            response = await self._client.request(
                method.upper(),
                path,
                params=request_params or None,
                json=request_json or None,
                headers=headers or None,
            )
        except httpx.RequestError as exc:
            raise RetryableExchangeError(str(exc)) from exc

        if response.status_code >= 500:
            raise RetryableExchangeError(f"lbank server error: {response.status_code}")
        if response.status_code == 429:
            raise RetryableExchangeError("lbank rate limited")
        if response.status_code >= 400:
            raise ExchangeError(f"lbank http error: {response.status_code}")

        try:
            payload = response.json()
        except ValueError as exc:
            raise RetryableExchangeError("lbank returned non-json response") from exc

        if isinstance(payload, dict):
            error_code = payload.get("error_code", payload.get("code"))
            success = payload.get("success")
            if (success is False) or (error_code not in (None, 0, "0", "")):
                message = payload.get("msg") or payload.get("message") or payload.get("result") or "lbank error"
                if str(error_code) in _RETRYABLE_ERROR_CODES:
                    raise RetryableExchangeError(f"lbank retryable error {error_code}: {message}")
                if response.status_code in {429}:
                    raise RetryableExchangeError(f"lbank rate limited: {message}")
                raise ExchangeError(f"lbank error {error_code}: {message}")
        return payload

    async def public_request(self, method: str, path: str, *, params: dict[str, Any] | None = None) -> Any:
        return await self._breaker.call(self._request_raw, method, path, params=params, auth=False)

    async def private_request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
    ) -> Any:
        return await self._breaker.call(
            self._request_raw,
            method,
            path,
            params=params,
            json_body=json_body,
            auth=True,
        )

    async def sync_time(self) -> None:
        try:
            payload = await self.public_request("GET", self.settings.lbank_public_time_path)
        except Exception as exc:
            logger.warning("Unable to sync LBank clock: %s", exc)
            return
        candidate = _unwrap_payload(payload)
        server_time: int | None = None
        if isinstance(candidate, (int, float)):
            server_time = int(candidate)
        elif isinstance(candidate, str) and candidate.isdigit():
            server_time = int(candidate)
        elif isinstance(candidate, dict):
            server_time = _as_int(
                candidate.get("serverTime")
                or candidate.get("timestamp")
                or candidate.get("time")
                or candidate.get("ts")
            )
        if server_time is None and isinstance(payload, dict):
            server_time = _as_int(payload.get("data") or payload.get("result") or payload.get("timestamp"))
        if server_time is not None:
            self._time_offset_ms = server_time - utc_now_ms()
            logger.info("Synced LBank clock offset_ms=%s", self._time_offset_ms)

    async def _call_with_retries(self, fn, *args, **kwargs):
        attempts = max(1, int(self.settings.http_retries) + 1)
        async for attempt in AsyncRetrying(
            reraise=True,
            stop=stop_after_attempt(attempts),
            wait=wait_exponential(multiplier=0.25, max=2.0),
            retry=retry_if_exception_type(RetryableExchangeError),
        ):
            with attempt:
                return await fn(*args, **kwargs)

    async def get_instrument(self, symbol: str) -> InstrumentSpec:
        return await self._call_with_retries(self._get_instrument_once, symbol)

    async def _get_instrument_once(self, symbol: str) -> InstrumentSpec:
        payload = await self.public_request(
            "GET",
            self.settings.lbank_public_instrument_path,
            params={"productGroup": self.settings.lbank_product_group},
        )
        items = _as_list(payload)
        for item in items:
            item_symbol = _first_str(item, ["symbol", "instrumentID", "instrumentId", "contractCode"])
            if item_symbol and item_symbol.upper() == symbol.upper():
                return InstrumentSpec(
                    symbol=item_symbol.upper(),
                    base_currency=_first_str(item, ["baseCurrency", "baseCoin", "base", "underlying"]),
                    clear_currency=_first_str(item, ["clearCurrency", "quoteCurrency", "settleCurrency", "clearCoin"]),
                    price_currency=_first_str(item, ["priceCurrency", "priceCoin", "quoteCurrency", "settleCurrency"]),
                    default_leverage=int(_first_float(item, ["defaultLeverage", "leverage", "maxLeverage"]) or 1),
                    max_order_volume=_first_float(item, ["maxOrderVolume", "maxVolume", "maxQty"]),
                    min_order_cost=_first_float(item, ["minOrderCost", "minNotional", "minTradeAmount"]) or 0.0,
                    min_order_volume=_first_float(item, ["minOrderVolume", "minVolume", "minQty"]) or 0.0,
                    price_tick=_first_float(item, ["priceTick", "pricePrecision", "tickSize"]) or 0.0,
                    price_limit_lower_value=_first_float(item, ["priceLimitLowerValue", "lowerLimitPrice"]),
                    price_limit_upper_value=_first_float(item, ["priceLimitUpperValue", "upperLimitPrice"]),
                    volume_multiple=_first_float(item, ["volumeMultiple", "contractSize", "multiplier"]) or 1.0,
                    volume_tick=_first_float(item, ["volumeTick", "volumePrecision", "qtyTick", "stepSize"]) or 0.0,
                )
        raise ExchangeError(f"instrument not found for symbol={symbol}")

    async def get_market_snapshot(self, symbol: str, depth: int = 5) -> MarketDepthSnapshot:
        return await self._call_with_retries(self._get_market_snapshot_once, symbol, depth)

    async def _get_market_snapshot_once(self, symbol: str, depth: int = 5) -> MarketDepthSnapshot:
        payload = await self.public_request(
            "GET",
            self.settings.lbank_public_market_order_path,
            params={
                "symbol": symbol,
                "productGroup": self.settings.lbank_product_group,
                "depth": depth,
            },
        )
        data = _unwrap_payload(payload)
        if not isinstance(data, dict):
            raise ExchangeError("unexpected market snapshot payload")

        asks: list[MarketDepthLevel] = []
        bids: list[MarketDepthLevel] = []
        for key, bucket in (("asks", asks), ("bids", bids), ("ask", asks), ("bid", bids)):
            items = data.get(key)
            if not isinstance(items, list):
                continue
            for item in items[:depth]:
                if isinstance(item, dict):
                    price = _first_float(item, ["price", "p", "rate"])
                    volume = _first_float(item, ["volume", "vol", "qty", "quantity"])
                    if price is not None and volume is not None:
                        bucket.append(MarketDepthLevel(price=price, volume=volume))
                elif isinstance(item, (list, tuple)) and len(item) >= 2:
                    try:
                        bucket.append(MarketDepthLevel(price=float(item[0]), volume=float(item[1])))
                    except (TypeError, ValueError):
                        continue

        last_price = _first_float(data, ["lastPrice", "last", "price", "markPrice", "markedPrice"])
        marked_price = _first_float(data, ["markPrice", "markedPrice", "lastPrice", "last"])
        timestamp_ms = _as_int(data.get("timestamp") or data.get("ts") or data.get("time"))

        if last_price is None or marked_price is None:
            ticker = await self._get_market_data_for_symbol(symbol)
            if ticker is not None:
                last_price = last_price or _first_float(ticker, ["lastPrice", "last", "underlyingPrice"])
                marked_price = marked_price or _first_float(ticker, ["markedPrice", "markPrice", "lastPrice"])

        return MarketDepthSnapshot(
            symbol=symbol.upper(),
            asks=asks,
            bids=bids,
            last_price=last_price,
            marked_price=marked_price,
            timestamp_ms=timestamp_ms or utc_now_ms(),
        )

    async def _get_market_data_for_symbol(self, symbol: str) -> dict[str, Any] | None:
        payload = await self.public_request(
            "GET",
            self.settings.lbank_public_market_data_path,
            params={"productGroup": self.settings.lbank_product_group},
        )
        for item in _as_list(payload):
            item_symbol = _first_str(item, ["symbol"])
            if item_symbol and item_symbol.upper() == symbol.upper():
                return item
        return None

    async def get_position(self, symbol: str) -> PositionSnapshot:
        return await self._call_with_retries(self._get_position_once, symbol)

    async def _get_position_once(self, symbol: str) -> PositionSnapshot:
        payload = await self.private_request(
            "GET",
            self.settings.lbank_private_position_path,
            params={"symbol": symbol, "productGroup": self.settings.lbank_product_group},
        )
        data = _unwrap_payload(payload)
        if isinstance(data, list):
            matched = None
            for item in data:
                if not isinstance(item, dict):
                    continue
                item_symbol = _first_str(item, ["symbol", "instrumentID", "contractCode"])
                if item_symbol and item_symbol.upper() == symbol.upper():
                    matched = item
                    break
            data = matched or next((item for item in data if isinstance(item, dict)), {})
        if not isinstance(data, dict):
            data = {}

        raw_quantity = _first_float(data, ["position", "holdVol", "size", "qty", "quantity", "availableVol"]) or 0.0
        raw_side = _first_str(data, ["positionSide", "posiDirection", "direction", "side", "type"])
        side = PositionSide.FLAT
        if abs(raw_quantity) > 1e-12:
            token = (raw_side or "").upper()
            if raw_quantity < 0 or token in _SHORT_SIDE_TOKENS:
                side = PositionSide.SHORT
            elif token in _LONG_SIDE_TOKENS:
                side = PositionSide.LONG
            else:
                side = PositionSide.LONG

        entry_price = _first_float(data, ["openPrice", "entryPrice", "avgPrice", "price"])
        mark_price = _first_float(data, ["markPrice", "lastPrice", "marketPrice"])
        leverage = _as_int(data.get("leverage") or data.get("userLeverage") or data.get("marginLeverage"))
        margin_mode = _first_str(data, ["marginMode", "marginType"])
        position_mode = _first_str(data, ["positionMode", "positionType", "tradeMode"])
        return PositionSnapshot(
            symbol=symbol.upper(),
            side=side,
            quantity=abs(raw_quantity),
            entry_price=entry_price,
            mark_price=mark_price,
            leverage=leverage,
            margin_mode=margin_mode,
            position_mode=position_mode,
            raw=data,
        )

    async def get_balance(self) -> BalanceSnapshot:
        return await self._call_with_retries(self._get_balance_once)

    async def _get_balance_once(self) -> BalanceSnapshot:
        # Official docs sign example for prv/account includes asset=USDT + productGroup.
        payload = await self.private_request(
            "GET",
            self.settings.lbank_private_account_path,
            params={
                "productGroup": self.settings.lbank_product_group,
                "asset": self.settings.lbank_asset,
            },
        )
        data = _unwrap_payload(payload)
        if isinstance(data, list):
            matched = None
            for item in data:
                if not isinstance(item, dict):
                    continue
                currency = _first_str(item, ["currency", "asset", "clearCurrency"])
                if currency and currency.upper() == self.settings.lbank_asset.upper():
                    matched = item
                    break
            data = matched or next((item for item in data if isinstance(item, dict)), {})
        if not isinstance(data, dict):
            data = {}
        wallet_balance = _first_float(data, ["walletBalance", "balance", "equity", "assetAmt", "marginBalance"]) or 0.0
        available_balance = _first_float(data, ["availableBalance", "available", "free", "usable", "availAmt"]) or wallet_balance
        equity = _first_float(data, ["equity", "marginBalance", "walletBalance", "balance"]) or wallet_balance
        unrealized = _first_float(data, ["unrealizedPnl", "unRealizedProfit", "pnl"]) or 0.0
        return BalanceSnapshot(
            currency=_first_str(data, ["currency", "asset", "clearCurrency"]) or self.settings.lbank_asset,
            wallet_balance=wallet_balance,
            available_balance=available_balance,
            equity=equity,
            unrealized_pnl=unrealized,
            raw=data,
        )

    async def set_leverage(self, symbol: str, leverage: int) -> None:
        await self._call_with_retries(self._set_leverage_once, symbol, leverage)

    async def _set_leverage_once(self, symbol: str, leverage: int) -> None:
        await self.private_request(
            "POST",
            self.settings.lbank_private_set_leverage_path,
            json_body={
                "symbol": symbol,
                "productGroup": self.settings.lbank_product_group,
                "leverage": leverage,
            },
        )

    async def set_margin_mode(self, symbol: str, margin_mode: str) -> None:
        await self._call_with_retries(self._set_margin_mode_once, symbol, margin_mode)

    async def _set_margin_mode_once(self, symbol: str, margin_mode: str) -> None:
        await self.private_request(
            "POST",
            self.settings.lbank_private_set_margin_mode_path,
            json_body={
                "symbol": symbol,
                "productGroup": self.settings.lbank_product_group,
                "marginMode": margin_mode.upper(),
            },
        )

    def _open_order_body(
        self,
        *,
        symbol: str,
        side: str,
        position_side: str,
        quantity: float,
        reference_price: float | None,
        stop_loss_price: float | None,
        take_profit_price: float | None,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {
            "symbol": symbol,
            "productGroup": self.settings.lbank_product_group,
            "side": side,
            "positionSide": position_side,
            "orderType": "MARKET",
            "volume": quantity,
            "quantity": quantity,
            "reduceOnly": False,
            "marginMode": self.settings.margin_mode.upper(),
            "referencePrice": reference_price,
        }
        if stop_loss_price is not None:
            body["stopLossPrice"] = stop_loss_price
            body["slTriggerPrice"] = stop_loss_price
        if take_profit_price is not None:
            body["takeProfitPrice"] = take_profit_price
            body["tpTriggerPrice"] = take_profit_price
        return body

    async def open_long(
        self,
        symbol: str,
        quantity: float,
        reference_price: float | None = None,
        *,
        stop_loss_price: float | None = None,
        take_profit_price: float | None = None,
    ) -> OrderExecutionResult:
        payload = await self._call_with_retries(
            self.private_request,
            "POST",
            self.settings.lbank_private_order_path,
            json_body=self._open_order_body(
                symbol=symbol,
                side="BUY",
                position_side="LONG",
                quantity=quantity,
                reference_price=reference_price,
                stop_loss_price=stop_loss_price,
                take_profit_price=take_profit_price,
            ),
        )
        return self._normalize_order_result(payload, symbol=symbol, side=PositionSide.LONG, quantity=quantity, reduce_only=False)

    async def open_short(
        self,
        symbol: str,
        quantity: float,
        reference_price: float | None = None,
        *,
        stop_loss_price: float | None = None,
        take_profit_price: float | None = None,
    ) -> OrderExecutionResult:
        payload = await self._call_with_retries(
            self.private_request,
            "POST",
            self.settings.lbank_private_order_path,
            json_body=self._open_order_body(
                symbol=symbol,
                side="SELL",
                position_side="SHORT",
                quantity=quantity,
                reference_price=reference_price,
                stop_loss_price=stop_loss_price,
                take_profit_price=take_profit_price,
            ),
        )
        return self._normalize_order_result(payload, symbol=symbol, side=PositionSide.SHORT, quantity=quantity, reduce_only=False)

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
        close_side = "SELL" if position.side == PositionSide.LONG else "BUY"
        # Closes use the private order path with reduceOnly/closePosition.
        # cancelOrder is for cancelling open working orders, not flattening positions.
        payload = await self._call_with_retries(
            self.private_request,
            "POST",
            self.settings.lbank_private_order_path,
            json_body={
                "symbol": symbol,
                "productGroup": self.settings.lbank_product_group,
                "side": close_side,
                "positionSide": position.side.value,
                "orderType": "MARKET",
                "volume": position.quantity,
                "quantity": position.quantity,
                "reduceOnly": True,
                "closePosition": True,
                "referencePrice": reference_price,
            },
        )
        return self._normalize_order_result(
            payload,
            symbol=symbol,
            side=PositionSide.FLAT,
            quantity=position.quantity,
            reduce_only=True,
        )

    def _normalize_order_result(
        self,
        payload: Any,
        *,
        symbol: str,
        side: PositionSide,
        quantity: float,
        reduce_only: bool,
    ) -> OrderExecutionResult:
        envelope = payload if isinstance(payload, dict) else {}
        data = _unwrap_payload(payload)
        if isinstance(data, list):
            data = next((item for item in data if isinstance(item, dict)), {})
        if not isinstance(data, dict):
            data = {}
        order_id = _first_str(data, ["orderId", "order_id", "id", "orderSysID"])
        execution_price = _first_float(data, ["avgPrice", "dealPrice", "price", "fillPrice"])
        status = _first_str(data, ["status", "orderStatus", "state"]) or "submitted"
        message = _first_str(data, ["msg", "message", "result"]) or _first_str(envelope, ["msg", "message"])
        error_code = envelope.get("error_code", envelope.get("code", data.get("error_code", data.get("code"))))
        success_flag = envelope.get("success", data.get("success"))
        failed_status = status.lower() in _FAILED_ORDER_STATUSES
        failed_code = error_code not in (None, 0, "0", "")
        failed_flag = success_flag is False
        success = not (failed_status or failed_code or failed_flag)
        if success and not order_id and status.lower() in {"submitted", "filled", "partially_filled", "partial"}:
            # Some responses only echo acceptance without an id; keep success but mark status.
            status = status or "accepted"
        return OrderExecutionResult(
            success=success,
            status=status,
            message=message,
            order_id=order_id,
            symbol=symbol.upper(),
            side=side,
            quantity=quantity,
            execution_price=execution_price,
            reduce_only=reduce_only,
            raw=data if data else envelope,
        )


class LBankExchangeAdapter(AbstractExchangeAdapter):
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.client = LBankClient(settings)

    async def warmup(self) -> None:
        await self.client.sync_time()
        await self.get_instrument(self.settings.trading_symbol)
        await self.get_market_snapshot(self.settings.trading_symbol)
        await self._verify_trading_mode()

    async def _verify_trading_mode(self) -> None:
        try:
            position = await self.get_position(self.settings.trading_symbol)
        except Exception as exc:
            logger.warning("Unable to verify live trading mode from position endpoint: %s", exc)
            return
        if position.position_mode and position.position_mode.upper() != self.settings.position_mode.upper():
            raise ConfigurationError(
                f"Position mode mismatch: exchange={position.position_mode} settings={self.settings.position_mode}"
            )
        if position.margin_mode and position.margin_mode.upper() != self.settings.margin_mode.upper():
            raise ConfigurationError(
                f"Margin mode mismatch: exchange={position.margin_mode} settings={self.settings.margin_mode}"
            )

    async def close(self) -> None:
        await self.client.close()

    async def get_instrument(self, symbol: str) -> InstrumentSpec:
        return await self.client.get_instrument(symbol)

    async def get_market_snapshot(self, symbol: str, depth: int = 5) -> MarketDepthSnapshot:
        return await self.client.get_market_snapshot(symbol, depth=depth)

    async def get_position(self, symbol: str) -> PositionSnapshot:
        return await self.client.get_position(symbol)

    async def get_balance(self) -> BalanceSnapshot:
        return await self.client.get_balance()

    async def set_leverage(self, symbol: str, leverage: int) -> None:
        await self.client.set_leverage(symbol, leverage)

    async def set_margin_mode(self, symbol: str, margin_mode: str) -> None:
        try:
            await self.client.set_margin_mode(symbol, margin_mode)
        except Exception as exc:
            logger.warning(
                "set_margin_mode best-effort failed (%s); ensure CROSS/ISOLATED in LBank UI: %s",
                margin_mode,
                exc,
            )
            try:
                position = await self.get_position(symbol)
            except Exception:
                return
            if position.margin_mode and position.margin_mode.upper() != margin_mode.upper():
                raise ConfigurationError(
                    f"Margin mode mismatch after set attempt: exchange={position.margin_mode} settings={margin_mode}. "
                    "Set Cross/Isolated in the LBank futures UI, then restart."
                ) from exc

    async def open_long(
        self,
        symbol: str,
        quantity: float,
        reference_price: float | None = None,
        *,
        stop_loss_price: float | None = None,
        take_profit_price: float | None = None,
    ) -> OrderExecutionResult:
        return await self.client.open_long(
            symbol,
            quantity,
            reference_price=reference_price,
            stop_loss_price=stop_loss_price,
            take_profit_price=take_profit_price,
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
        return await self.client.open_short(
            symbol,
            quantity,
            reference_price=reference_price,
            stop_loss_price=stop_loss_price,
            take_profit_price=take_profit_price,
        )

    async def close_position(self, symbol: str, reference_price: float | None = None) -> OrderExecutionResult:
        return await self.client.close_position(symbol, reference_price=reference_price)
