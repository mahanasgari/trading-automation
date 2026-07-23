from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.core.config import Settings
from app.core.security import sign_webhook_payload
from app.core.time import utc_now_ms


def build_signal(settings: Settings, nonce: str) -> dict:
    payload = {
        "strategy": settings.strategy_name,
        "signal": "LONG_ENTRY",
        "symbol": settings.trading_symbol,
        "timeframe": settings.timeframe,
        "price": 0.18231,
        "timestamp_ms": utc_now_ms(),
        "nonce": nonce,
        "order_type": "MARKET",
        "slippage_tolerance": settings.slippage_tolerance,
    }
    payload["signature"] = sign_webhook_payload(payload, settings.webhook_secret)
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(description="Mock-mode smoke test against a running bot")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--wait-seconds", type=float, default=1.5)
    args = parser.parse_args()

    settings = Settings(_env_file=ROOT / ".env")
    if settings.is_live_exchange:
        print("Refusing to run smoke script while EXCHANGE_MODE=live")
        return 2

    with httpx.Client(base_url=args.base_url, timeout=10.0, trust_env=False) as client:
        health = client.get("/health")
        health.raise_for_status()
        print("health", health.json())

        nonce = f"smoke-{utc_now_ms()}"
        signal = build_signal(settings, nonce)
        response = client.post("/signal", json=signal)
        response.raise_for_status()
        print("signal", response.json())

        time.sleep(args.wait_seconds)

        position = client.get("/position", headers={"X-Ops-Token": settings.effective_ops_token})
        position.raise_for_status()
        print("position", position.json())

        health_after = client.get("/health")
        health_after.raise_for_status()
        print("health_after", health_after.json())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
