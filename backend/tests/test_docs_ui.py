from __future__ import annotations

from fastapi.testclient import TestClient

from app.core.docs_catalog import DOC_CATALOG, get_doc, list_docs, read_doc_markdown, resolve_doc_path
from app.exchange.mock import MockExchangeAdapter
from app.main import create_app
from app.repositories.sqlite import SQLiteRepository
from app.services.runtime import build_runtime
from app.services.telegram_bot import TelegramService

from tests.conftest import make_settings


def _client(tmp_path):
    settings = make_settings(tmp_path, env_file_path=tmp_path / ".env")
    (tmp_path / ".env").write_text("EXCHANGE_MODE=mock\nWEBHOOK_SECRET=webhook-secret\n", encoding="utf-8")
    repository = SQLiteRepository(settings.database_path)
    exchange = MockExchangeAdapter(
        trading_symbol=settings.trading_symbol,
        leverage=settings.leverage,
        margin_mode=settings.margin_mode,
        position_mode=settings.position_mode,
    )
    runtime = build_runtime(settings, exchange=exchange, repository=repository)
    app = create_app(settings, runtime)
    return settings, repository, TestClient(app)


def test_docs_catalog_allowlist_resolves() -> None:
    assert len(list_docs()) == len(DOC_CATALOG)
    for entry in DOC_CATALOG:
        assert get_doc(entry.slug) is entry
        path = resolve_doc_path(entry)
        assert path is not None and path.is_file()
        loaded = read_doc_markdown(entry.slug)
        assert loaded is not None
        assert loaded[0].slug == entry.slug
        assert len(loaded[1]) > 20


def test_docs_unknown_slug_returns_none() -> None:
    assert get_doc("not-a-real-doc") is None
    assert read_doc_markdown("not-a-real-doc") is None
    assert read_doc_markdown("../etc/passwd") is None
    assert read_doc_markdown("..\\windows") is None


def test_docs_routes_require_login_and_render(tmp_path) -> None:
    settings, repository, client_cm = _client(tmp_path)
    with client_cm as client:
        assert client.get("/ui/docs", follow_redirects=False).status_code in {303, 401, 302}
        # unauthenticated may redirect to login
        unauth = client.get("/ui/docs")
        assert unauth.status_code in {200, 303, 302}
        if unauth.status_code == 200:
            assert "login" in unauth.url.path or "Sign in" in unauth.text or "OPS" in unauth.text

        login = client.post("/ui/login", data={"token": settings.effective_ops_token}, follow_redirects=False)
        assert login.status_code in {302, 303}

        index = client.get("/ui/docs")
        assert index.status_code == 200
        assert "Docs" in index.text
        assert "TradingView webhook" in index.text
        assert "DEMO" in index.text or "MOCK" in index.text

        page = client.get("/ui/docs/webhook")
        assert page.status_code == 200
        assert "Webhook URL" in page.text or "webhook" in page.text.lower()

        email = client.get("/ui/docs/email")
        assert email.status_code == 200
        assert "email" in email.text.lower()

        missing = client.get("/ui/docs/does-not-exist")
        assert missing.status_code == 404

        traversal = client.get("/ui/docs/../email")
        assert traversal.status_code in {404, 422}

        assert client.get("/ui/docs/%2e%2e%2femail").status_code in {404, 422}

    repository.close()


def test_telegram_registers_stop_start_help_handlers() -> None:
    """Ensure command aliases are wired on the service module surface."""
    import inspect

    source = inspect.getsource(TelegramService.start)
    assert 'CommandHandler("stop"' in source
    assert 'CommandHandler("start"' in source
    assert 'CommandHandler("help"' in source
    assert 'CommandHandler("pause"' in source
    assert 'CommandHandler("resume"' in source
