from __future__ import annotations

from app.core.security import lbank_sign_hmac, sign_webhook_payload, verify_webhook_signature


def test_lbank_hmac_signature_matches_official_example() -> None:
    params = {
        "api_key": "fb4e39e5-6a06-4291-9f80-d10176a0badd",
        "asset": "USDT",
        "echostr": "echostr123456789012345678901234567890",
        "productGroup": "SwapU",
        "signature_method": "HmacSHA256",
        "timestamp": 1665990154559,
    }
    secret = "093F44F700FC48F17DDB67390C895CE5"
    expected = "809133cb69a17beba0be076b99b4d90de872476e36da87978ab2889970ccd06d"
    assert lbank_sign_hmac(params, secret) == expected


def test_webhook_signature_round_trip() -> None:
    payload = {
        "strategy": "Ichimoku4",
        "signal": "LONG_ENTRY",
        "symbol": "DOGEUSDT",
        "timeframe": "5m",
        "price": 0.18231,
        "timestamp_ms": 1721231231000,
        "nonce": "nonce-1",
        "order_type": "MARKET",
        "slippage_tolerance": 0.01,
    }
    secret = "webhook-secret"
    signature = sign_webhook_payload(payload, secret)
    assert verify_webhook_signature(payload, signature, secret)
    assert not verify_webhook_signature(payload, signature, "wrong-secret")

