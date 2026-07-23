from __future__ import annotations

from app.core.config import Settings
from app.domain.models import PositionSide
from app.exchange.lbank import LBankClient


def _client() -> LBankClient:
    settings = Settings(_env_file=None, exchange_mode="mock", http_retries=1)
    return LBankClient(settings)


def test_normalize_order_result_rejects_failed_status() -> None:
    client = _client()
    result = client._normalize_order_result(
        {"success": True, "error_code": 0, "data": {"status": "rejected", "orderId": "x"}},
        symbol="DOGEUSDT",
        side=PositionSide.LONG,
        quantity=10,
        reduce_only=False,
    )
    assert result.success is False
    assert result.status == "rejected"


def test_normalize_order_result_rejects_error_code() -> None:
    client = _client()
    result = client._normalize_order_result(
        {"success": False, "error_code": 35, "msg": "Insufficient balance", "data": {}},
        symbol="DOGEUSDT",
        side=PositionSide.LONG,
        quantity=10,
        reduce_only=False,
    )
    assert result.success is False
    assert "Insufficient" in (result.message or "")


def test_normalize_order_result_accepts_submitted() -> None:
    client = _client()
    result = client._normalize_order_result(
        {"success": True, "error_code": 0, "data": {"orderId": "abc", "status": "filled", "avgPrice": "0.07"}},
        symbol="DOGEUSDT",
        side=PositionSide.LONG,
        quantity=10,
        reduce_only=False,
    )
    assert result.success is True
    assert result.order_id == "abc"
    assert result.execution_price == 0.07
