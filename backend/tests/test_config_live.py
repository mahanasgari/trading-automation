from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_live_mode_requires_credentials_and_secret() -> None:
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            exchange_mode="live",
            lbank_api_key="",
            lbank_api_secret="",
            webhook_secret="change-me",
        )


def test_live_mode_rejects_default_webhook_secret() -> None:
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            exchange_mode="live",
            lbank_api_key="key",
            lbank_api_secret="secret",
            webhook_secret="change-me",
        )


def test_live_mode_accepts_hardened_settings() -> None:
    settings = Settings(
        _env_file=None,
        exchange_mode="live",
        lbank_api_key="key",
        lbank_api_secret="secret",
        webhook_secret="super-secret-webhook",
        ops_token="ops-secret",
        worker_concurrency=1,
    )
    assert settings.is_live_exchange is True
    assert settings.effective_ops_token == "ops-secret"


def test_live_mode_rejects_worker_concurrency_gt_one() -> None:
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            exchange_mode="live",
            lbank_api_key="key",
            lbank_api_secret="secret",
            webhook_secret="super-secret-webhook",
            worker_concurrency=2,
        )
