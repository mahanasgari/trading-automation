from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_DEFAULT_WEBHOOK_SECRETS = {"", "change-me", "webhook-secret"}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    environment: str = Field(default="development", alias="ENVIRONMENT")
    exchange_mode: str = Field(default="mock", alias="EXCHANGE_MODE")

    lbank_api_key: str = Field(default="", alias="LBANK_API_KEY")
    lbank_api_secret: str = Field(default="", alias="LBANK_API_SECRET")
    lbank_base_url: str = Field(default="https://lbkperp.lbank.com", alias="LBANK_BASE_URL")
    lbank_product_group: str = Field(default="SwapU", alias="LBANK_PRODUCT_GROUP")
    lbank_asset: str = Field(default="USDT", alias="LBANK_ASSET")
    lbank_public_time_path: str = Field(default="/cfd/openApi/v1/pub/getTime", alias="LBANK_PUBLIC_TIME_PATH")
    lbank_public_instrument_path: str = Field(default="/cfd/openApi/v1/pub/instrument", alias="LBANK_PUBLIC_INSTRUMENT_PATH")
    lbank_public_market_data_path: str = Field(default="/cfd/openApi/v1/pub/marketData", alias="LBANK_PUBLIC_MARKET_DATA_PATH")
    lbank_public_market_order_path: str = Field(default="/cfd/openApi/v1/pub/marketOrder", alias="LBANK_PUBLIC_MARKET_ORDER_PATH")
    lbank_private_account_path: str = Field(default="/cfd/openApi/v1/prv/account", alias="LBANK_PRIVATE_ACCOUNT_PATH")
    lbank_private_position_path: str = Field(default="/cfd/openApi/v1/prv/position", alias="LBANK_PRIVATE_POSITION_PATH")
    lbank_private_order_path: str = Field(default="/cfd/openApi/v1/prv/order", alias="LBANK_PRIVATE_ORDER_PATH")
    lbank_private_cancel_order_path: str = Field(default="/cfd/openApi/v1/prv/cancelOrder", alias="LBANK_PRIVATE_CANCEL_ORDER_PATH")
    lbank_private_set_leverage_path: str = Field(default="/cfd/openApi/v1/prv/setLeverage", alias="LBANK_PRIVATE_SET_LEVERAGE_PATH")
    lbank_private_set_margin_mode_path: str = Field(
        default="/cfd/openApi/v1/prv/setMarginMode",
        alias="LBANK_PRIVATE_SET_MARGIN_MODE_PATH",
    )

    trading_symbol: str = Field(default="DOGEUSDT", alias="TRADING_SYMBOL")
    timeframe: str = Field(default="5m", alias="TIMEFRAME")
    strategy_name: str = Field(default="Ichimoku4", alias="STRATEGY_NAME")
    leverage: int = Field(default=10, alias="LEVERAGE", ge=1, le=125)
    order_size_usdt: float = Field(default=100.0, alias="ORDER_SIZE_USDT", gt=0)
    order_size_mode: str = Field(default="balance_pct", alias="ORDER_SIZE_MODE")
    order_size_balance_pct: float = Field(default=10.0, alias="ORDER_SIZE_BALANCE_PCT", gt=0, le=100)
    position_mode: str = Field(default="ONE_WAY", alias="POSITION_MODE")
    margin_mode: str = Field(default="CROSS", alias="MARGIN_MODE")
    stop_loss_pct: float = Field(default=0.01, alias="STOP_LOSS_PCT", ge=0.0, le=1.0)
    take_profit_pct: float = Field(default=0.02, alias="TAKE_PROFIT_PCT", ge=0.0, le=1.0)
    bracket_poll_seconds: float = Field(default=2.0, alias="BRACKET_POLL_SECONDS", ge=0.5, le=60.0)

    webhook_secret: str = Field(default="change-me", alias="WEBHOOK_SECRET")
    ops_token: str = Field(default="", alias="OPS_TOKEN")
    max_signal_age_ms: int = Field(default=30_000, alias="MAX_SIGNAL_AGE_MS", ge=1_000)
    slippage_tolerance: float = Field(default=0.002, alias="SLIPPAGE_TOLERANCE", ge=0.0, le=1.0)

    database_path: Path = Field(default=Path("data/lbank_bot.sqlite3"), alias="DATABASE_PATH")
    queue_maxsize: int = Field(default=1000, alias="QUEUE_MAXSIZE", ge=1)
    worker_concurrency: int = Field(default=1, alias="WORKER_CONCURRENCY", ge=1, le=8)
    http_timeout_seconds: float = Field(default=10.0, alias="HTTP_TIMEOUT_SECONDS", ge=1.0, le=60.0)
    http_retries: int = Field(default=3, alias="HTTP_RETRIES", ge=0, le=10)

    telegram_enabled: bool = Field(default=False, alias="TELEGRAM_ENABLED")
    telegram_bot_token: str = Field(default="", alias="TELEGRAM_BOT_TOKEN")
    telegram_admin_ids: str = Field(default="", alias="TELEGRAM_ADMIN_IDS")
    allow_ui_restart: bool = Field(default=False, alias="ALLOW_UI_RESTART")
    env_file_path: Path = Field(default=Path(".env"), alias="ENV_FILE_PATH")

    @property
    def is_live_exchange(self) -> bool:
        return self.exchange_mode.lower() == "live"

    @property
    def effective_ops_token(self) -> str:
        return self.ops_token or self.webhook_secret

    @property
    def webhook_secret_is_default(self) -> bool:
        return self.webhook_secret.strip().lower() in _DEFAULT_WEBHOOK_SECRETS

    @property
    def webhook_ready(self) -> bool:
        if self.is_live_exchange:
            return not self.webhook_secret_is_default
        return bool(self.webhook_secret.strip())

    @property
    def telegram_admin_id_set(self) -> set[int]:
        ids: set[int] = set()
        for part in self.telegram_admin_ids.split(","):
            part = part.strip()
            if not part:
                continue
            try:
                ids.add(int(part))
            except ValueError:
                continue
        return ids

    @model_validator(mode="after")
    def _validate_live_settings(self) -> Settings:
        mode = self.order_size_mode.strip().lower()
        if mode not in {"balance_pct", "fixed"}:
            raise ValueError("ORDER_SIZE_MODE must be balance_pct or fixed")
        object.__setattr__(self, "order_size_mode", mode)
        margin = self.margin_mode.strip().upper()
        if margin not in {"CROSS", "ISOLATED"}:
            raise ValueError("MARGIN_MODE must be CROSS or ISOLATED")
        object.__setattr__(self, "margin_mode", margin)
        if not self.is_live_exchange:
            return self
        if not self.lbank_api_key or not self.lbank_api_secret:
            raise ValueError("LBANK_API_KEY and LBANK_API_SECRET are required when EXCHANGE_MODE=live")
        if self.webhook_secret.strip().lower() in _DEFAULT_WEBHOOK_SECRETS:
            raise ValueError("WEBHOOK_SECRET must be a non-default value when EXCHANGE_MODE=live")
        if self.worker_concurrency != 1:
            raise ValueError("WORKER_CONCURRENCY must be 1 for live single-symbol trading")
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
