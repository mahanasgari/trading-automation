from __future__ import annotations

import hashlib
import hmac
import json
import random
import string
from collections.abc import Mapping
from typing import Any


_ECHOSTR_ALPHABET = string.ascii_letters + string.digits


def canonical_json(data: Mapping[str, Any]) -> str:
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sign_webhook_payload(payload: Mapping[str, Any], secret: str) -> str:
    message = canonical_json(payload)
    return hmac.new(secret.encode("utf-8"), message.encode("utf-8"), hashlib.sha256).hexdigest()


def verify_webhook_signature(payload: Mapping[str, Any], signature: str | None, secret: str) -> bool:
    if not signature:
        return False
    expected = sign_webhook_payload(payload, secret)
    return hmac.compare_digest(expected, signature.lower())


def generate_echostr(length: int = 32) -> str:
    if length < 30 or length > 40:
        raise ValueError("echostr length must be between 30 and 40 characters")
    rng = random.SystemRandom()
    return "".join(rng.choice(_ECHOSTR_ALPHABET) for _ in range(length))


def lbank_prepare_signature(params: Mapping[str, Any]) -> str:
    normalized = {
        key: value
        for key, value in params.items()
        if value is not None and key != "sign"
    }
    query = "&".join(f"{key}={normalized[key]}" for key in sorted(normalized))
    return hashlib.md5(query.encode("utf-8")).hexdigest().upper()


def lbank_sign_hmac(params: Mapping[str, Any], secret: str) -> str:
    prepared = lbank_prepare_signature(params)
    return hmac.new(secret.encode("utf-8"), prepared.encode("utf-8"), hashlib.sha256).hexdigest()

