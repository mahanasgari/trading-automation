from __future__ import annotations

from pathlib import Path

from app.core.env_utils import update_exchange_mode_in_env
from app.repositories.sqlite import SQLiteRepository


def test_events_insert_and_list(tmp_path: Path) -> None:
    repo = SQLiteRepository(tmp_path / "bot.sqlite3")
    event_id = repo.add_event(level="info", source="test", message="hello", payload={"a": 1})
    assert event_id > 0
    items = repo.list_events(limit=10)
    assert len(items) == 1
    assert items[0]["message"] == "hello"
    assert items[0]["source"] == "test"
    assert repo.ping() is True
    repo.close()


def test_update_exchange_mode_in_env(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text("WEBHOOK_SECRET=abc\nEXCHANGE_MODE=mock\n", encoding="utf-8")
    update_exchange_mode_in_env(env, "live")
    text = env.read_text(encoding="utf-8")
    assert "EXCHANGE_MODE=live" in text
    assert "WEBHOOK_SECRET=abc" in text
    update_exchange_mode_in_env(env, "mock")
    assert "EXCHANGE_MODE=mock" in env.read_text(encoding="utf-8")
