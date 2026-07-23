from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Awaitable, Callable, TypeVar

from app.core.exceptions import CircuitBreakerOpen
from app.core.time import utc_now_ms

T = TypeVar("T")


class CircuitState(str, Enum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


@dataclass
class CircuitBreaker:
    failure_threshold: int = 5
    recovery_timeout_seconds: int = 30
    state: CircuitState = CircuitState.CLOSED
    failure_count: int = 0
    opened_at_ms: int | None = None
    half_open_success_count: int = 0
    half_open_success_threshold: int = 1
    _last_error: Exception | None = field(default=None, repr=False)

    def _can_attempt(self) -> bool:
        if self.state == CircuitState.CLOSED:
            return True
        if self.state == CircuitState.OPEN:
            if self.opened_at_ms is None:
                return False
            elapsed_ms = utc_now_ms() - self.opened_at_ms
            if elapsed_ms >= self.recovery_timeout_seconds * 1000:
                self.state = CircuitState.HALF_OPEN
                self.half_open_success_count = 0
                return True
            return False
        return True

    def _mark_success(self) -> None:
        self.failure_count = 0
        self._last_error = None
        if self.state == CircuitState.HALF_OPEN:
            self.half_open_success_count += 1
            if self.half_open_success_count >= self.half_open_success_threshold:
                self.state = CircuitState.CLOSED
                self.half_open_success_count = 0
                self.opened_at_ms = None
        else:
            self.state = CircuitState.CLOSED
            self.opened_at_ms = None

    def _mark_failure(self, error: Exception) -> None:
        self._last_error = error
        self.failure_count += 1
        if self.failure_count >= self.failure_threshold:
            self.state = CircuitState.OPEN
            self.opened_at_ms = utc_now_ms()

    async def call(self, func: Callable[..., Awaitable[T]], *args: object, **kwargs: object) -> T:
        if not self._can_attempt():
            raise CircuitBreakerOpen(f"circuit breaker open: {self._last_error!r}")
        try:
            result = await func(*args, **kwargs)
        except Exception as exc:
            self._mark_failure(exc)
            raise
        self._mark_success()
        return result

