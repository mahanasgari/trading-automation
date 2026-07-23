from __future__ import annotations

import time


def utc_now_ms() -> int:
    return int(time.time() * 1000)


def signal_age_ms(timestamp_ms: int, now_ms: int | None = None) -> int:
    current = utc_now_ms() if now_ms is None else now_ms
    return current - timestamp_ms

