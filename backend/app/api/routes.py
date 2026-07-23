from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from app.api.deps import require_ops_token, verify_webhook_token
from app.core.exceptions import SignatureVerificationError
from app.core.time import utc_now_ms
from app.domain.models import SignalContract, SignalGateResult
from app.services.tv_adapter import TradingViewAlert, is_tradingview_payload, tradingview_to_signal_contract

router = APIRouter()


def _runtime(request: Request):
    return request.app.state.runtime


@router.post("/signal", response_model=SignalGateResult)
async def handle_signal(request: Request) -> SignalGateResult:
    """Accept either signed SignalContract JSON or TradingView alert JSON.

    TradingView path requires ?token=WEBHOOK_SECRET or X-Webhook-Token header.
    Signed contracts validate HMAC as before.
    """
    runtime = _runtime(request)
    body = await request.json()
    if not isinstance(body, dict):
        raise SignatureVerificationError("signal body must be a JSON object")

    if is_tradingview_payload(body):
        verify_webhook_token(
            request,
            token=request.query_params.get("token"),
            header_token=request.headers.get("X-Webhook-Token"),
        )
        alert = TradingViewAlert.model_validate(body)
        signal = tradingview_to_signal_contract(alert, runtime.settings)
        result = await runtime.signal_service.accept_signal(signal)
        if result.status == "received":
            runtime.repository.update_signal_meta(
                signal.nonce,
                meta={
                    "tv_comment": alert.comment,
                    "tv_size": alert.size,
                    "tv_action": alert.action,
                    "tv_position": alert.position,
                    "tv_ticker": alert.ticker,
                },
            )
        return result

    signal = SignalContract.model_validate(body)
    return await runtime.signal_service.accept_signal(signal)


@router.get("/health")
async def health(request: Request) -> dict[str, object]:
    runtime = _runtime(request)
    repository = runtime.repository
    return {
        "status": "healthy",
        "exchange_mode": runtime.settings.exchange_mode,
        "paused": runtime.paused,
        "queue_depth": runtime.queue_depth,
        "signals_queued": repository.count_signals_by_status("queued"),
        "signals_processing": repository.count_signals_by_status("processing"),
        "signals_processed": repository.count_signals_by_status("processed"),
        "signals_failed": repository.count_signals_by_status("failed"),
        "last_signal_at_ms": repository.get_last_signal_at_ms(),
        "last_trade_at_ms": repository.get_last_trade_at_ms(),
        "last_position_sync_at_ms": runtime.position_service.last_sync_at_ms,
        "worker_running": runtime.is_worker_running(),
        "started_at_ms": runtime.started_at_ms,
        "timestamp_ms": utc_now_ms(),
    }


@router.get("/position", dependencies=[Depends(require_ops_token)])
async def get_position(request: Request) -> dict[str, object]:
    runtime = _runtime(request)
    position = await runtime.position_service.refresh_position(runtime.settings.trading_symbol)
    balance = await runtime.position_service.get_balance()
    return {
        "position": position.model_dump(mode="json"),
        "balance": balance.model_dump(mode="json"),
        "last_sync_at_ms": runtime.position_service.last_sync_at_ms,
    }
