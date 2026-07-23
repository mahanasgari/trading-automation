class BotError(Exception):
    """Base exception for the bot."""


class ConfigurationError(BotError):
    """Raised when runtime configuration is invalid or incomplete."""


class SignalValidationError(BotError):
    """Raised when an inbound webhook signal cannot be authenticated or parsed."""


class SignatureVerificationError(SignalValidationError):
    """Raised when the webhook signature does not match."""


class StaleSignalError(SignalValidationError):
    """Raised when the webhook timestamp is too old."""


class DuplicateSignalError(SignalValidationError):
    """Raised when a signal nonce has already been processed."""


class UnsupportedSignalError(SignalValidationError):
    """Raised when the signal violates current v1 constraints."""


class ExchangeError(BotError):
    """Raised for exchange-side failures."""


class RetryableExchangeError(ExchangeError):
    """Raised for transient exchange failures that are safe to retry."""


class CircuitBreakerOpen(ExchangeError):
    """Raised when the circuit breaker is open."""


class OrderSizingError(BotError):
    """Raised when the requested order size cannot be converted safely."""


class PositionSyncError(ExchangeError):
    """Raised when internal state diverges from exchange state."""


class QueueFullError(BotError):
    """Raised when the async signal queue is full."""
