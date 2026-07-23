from __future__ import annotations

from fastapi.testclient import TestClient

from app.exchange.mock import MockExchangeAdapter
from app.main import create_app
from app.repositories.sqlite import SQLiteRepository
from app.services.runtime import build_runtime

from tests.conftest import make_settings, make_signal


def test_signal_endpoint_accepts_signed_and_tv_payload(tmp_path) -> None:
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

    with TestClient(app) as client:
        signal = make_signal(settings, nonce="api-nonce")
        response = client.post("/signal", json=signal.model_dump(mode="json"))
        assert response.status_code == 200
        assert response.json()["status"] == "received"

        tv = {
            "ticker": "DOGEUSDT.P",
            "action": "buy",
            "position": "long",
            "size": "100",
            "price": "0.07160",
            "comment": "Entry Long by Conv+Kumo",
        }
        assert client.post("/signal", json=tv).status_code == 401
        ok = client.post(f"/signal?token={settings.webhook_secret}", json=tv)
        assert ok.status_code == 200

        assert client.get("/position").status_code == 401
        assert client.get("/position", headers={"X-Ops-Token": settings.effective_ops_token}).status_code == 200

        login = client.post("/ui/login", data={"token": settings.effective_ops_token}, follow_redirects=False)
        assert login.status_code in {302, 303}

        assert client.get("/ui").status_code == 200
        assert client.get("/ui/status").status_code == 200
        assert client.get("/ui/orders").status_code == 200
        assert client.get("/ui/signals").status_code == 200
        assert client.get("/ui/logs").status_code == 200
        assert client.get("/ui/setup").status_code == 200
        assert client.get("/ui/mode").status_code == 200
        assert client.get("/ui/docs").status_code == 200
        assert client.get("/ui/docs/start-here").status_code == 200
        assert "DEMO" in client.get("/ui").text or "LIVE" in client.get("/ui").text

        system = client.get("/api/dashboard/system")
        assert system.status_code == 200
        body = system.json()
        assert "checks" in body
        assert "webhook" in body["checks"]
        assert body["db_ok"] is True

        events = client.get("/api/dashboard/events")
        assert events.status_code == 200
        assert isinstance(events.json()["items"], list)

        mode = client.post("/api/dashboard/mode", json={"mode": "mock"})
        assert mode.status_code == 200
        assert mode.json()["restart_required"] is True

        assert client.get("/api/dashboard/home-panel").status_code == 200
        assert client.get("/api/dashboard/orders-panel").status_code == 200

    repository.close()
