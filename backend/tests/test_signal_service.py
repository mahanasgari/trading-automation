from __future__ import annotations

import asyncio

import pytest

from app.core.exceptions import SignatureVerificationError
from app.repositories.sqlite import SQLiteRepository
from app.services.signal_service import SignalService

from tests.conftest import make_settings, make_signal


def test_signal_service_accepts_and_deduplicates(tmp_path) -> None:
    settings = make_settings(tmp_path)
    repository = SQLiteRepository(settings.database_path)
    queue = asyncio.Queue(maxsize=settings.queue_maxsize)
    service = SignalService(settings, repository, queue)

    signal = make_signal(settings, nonce="nonce-1")
    result = asyncio.run(service.accept_signal(signal))

    assert result.status == "received"
    assert queue.qsize() == 1
    stored = repository.get_signal("nonce-1")
    assert stored is not None
    assert stored["status"] == "queued"

    duplicate = asyncio.run(service.accept_signal(signal))
    assert duplicate.status == "ignored"
    assert duplicate.reason == "duplicate_nonce"
    assert queue.qsize() == 1

    repository.close()


def test_signal_service_rejects_stale_signal(tmp_path) -> None:
    settings = make_settings(tmp_path)
    repository = SQLiteRepository(settings.database_path)
    queue = asyncio.Queue(maxsize=settings.queue_maxsize)
    service = SignalService(settings, repository, queue)

    stale_signal = make_signal(settings, nonce="nonce-stale", timestamp_ms=1_700_000_000_000)
    result = asyncio.run(service.accept_signal(stale_signal))

    assert result.status == "ignored"
    assert result.reason == "signal_too_old"
    assert queue.qsize() == 0
    stored = repository.get_signal("nonce-stale")
    assert stored is not None
    assert stored["status"] == "ignored"

    repository.close()


def test_signal_service_rejects_invalid_signature(tmp_path) -> None:
    settings = make_settings(tmp_path)
    repository = SQLiteRepository(settings.database_path)
    queue = asyncio.Queue(maxsize=settings.queue_maxsize)
    service = SignalService(settings, repository, queue)

    signal = make_signal(settings, nonce="nonce-bad").model_copy(update={"signature": "bad"})

    with pytest.raises(SignatureVerificationError):
        asyncio.run(service.accept_signal(signal))

    assert queue.qsize() == 0
    assert repository.get_signal("nonce-bad") is None
    repository.close()

