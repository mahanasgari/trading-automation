from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path
from typing import Any

from app.core.time import utc_now_ms
from app.domain.models import SignalContract, TradeRecord


class SQLiteRepository:
    def __init__(self, db_path: str | Path) -> None:
        self.path = Path(db_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(self.path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._ensure_schema()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def _ensure_schema(self) -> None:
        with self._lock:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS signals (
                    nonce TEXT PRIMARY KEY,
                    strategy TEXT NOT NULL,
                    signal TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    timeframe TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    signature TEXT NOT NULL,
                    status TEXT NOT NULL,
                    reason TEXT,
                    received_at_ms INTEGER NOT NULL,
                    processed_at_ms INTEGER,
                    updated_at_ms INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS trades (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    signal_nonce TEXT NOT NULL,
                    strategy TEXT NOT NULL,
                    signal TEXT NOT NULL,
                    action TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    side TEXT NOT NULL,
                    quantity REAL NOT NULL,
                    reference_price REAL NOT NULL,
                    execution_price REAL,
                    order_id TEXT,
                    status TEXT NOT NULL,
                    pnl REAL,
                    position_before_json TEXT NOT NULL,
                    position_after_json TEXT NOT NULL,
                    raw_response_json TEXT NOT NULL,
                    created_at_ms INTEGER NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_trades_signal_nonce ON trades(signal_nonce);
                CREATE INDEX IF NOT EXISTS idx_signals_status ON signals(status);

                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    level TEXT NOT NULL,
                    source TEXT NOT NULL,
                    message TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    created_at_ms INTEGER NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_events_created ON events(created_at_ms DESC);
                """
            )
            self._conn.commit()

    def insert_signal(
        self,
        signal: SignalContract,
        *,
        status: str,
        reason: str | None = None,
        received_at_ms: int | None = None,
        processed_at_ms: int | None = None,
    ) -> bool:
        received_at_ms = utc_now_ms() if received_at_ms is None else received_at_ms
        payload_json = json.dumps(signal.to_repository_payload(), sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        with self._lock:
            cursor = self._conn.execute(
                """
                INSERT OR IGNORE INTO signals (
                    nonce, strategy, signal, symbol, timeframe, payload_json, signature,
                    status, reason, received_at_ms, processed_at_ms, updated_at_ms
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    signal.nonce,
                    signal.strategy,
                    signal.signal.value,
                    signal.symbol,
                    signal.timeframe,
                    payload_json,
                    signal.signature,
                    status,
                    reason,
                    received_at_ms,
                    processed_at_ms,
                    utc_now_ms(),
                ),
            )
            self._conn.commit()
            return cursor.rowcount == 1

    def update_signal_status(
        self,
        nonce: str,
        *,
        status: str,
        reason: str | None = None,
        processed_at_ms: int | None = None,
    ) -> None:
        with self._lock:
            self._conn.execute(
                """
                UPDATE signals
                SET status = ?, reason = ?, processed_at_ms = ?, updated_at_ms = ?
                WHERE nonce = ?
                """,
                (status, reason, processed_at_ms, utc_now_ms(), nonce),
            )
            self._conn.commit()

    def get_signal(self, nonce: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM signals WHERE nonce = ?", (nonce,)).fetchone()
            if row is None:
                return None
            return dict(row)

    def count_signals_by_status(self, status: str) -> int:
        with self._lock:
            row = self._conn.execute("SELECT COUNT(*) AS count FROM signals WHERE status = ?", (status,)).fetchone()
            return int(row["count"] if row is not None else 0)

    def save_trade(self, trade: TradeRecord) -> int:
        with self._lock:
            cursor = self._conn.execute(
                """
                INSERT INTO trades (
                    signal_nonce, strategy, signal, action, symbol, side, quantity,
                    reference_price, execution_price, order_id, status, pnl,
                    position_before_json, position_after_json, raw_response_json,
                    created_at_ms
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    trade.signal_nonce,
                    trade.strategy,
                    trade.signal.value,
                    trade.action.value,
                    trade.symbol,
                    trade.side.value,
                    trade.quantity,
                    trade.reference_price,
                    trade.execution_price,
                    trade.order_id,
                    trade.status,
                    trade.pnl,
                    json.dumps(trade.position_before, sort_keys=True, separators=(",", ":"), ensure_ascii=False),
                    json.dumps(trade.position_after, sort_keys=True, separators=(",", ":"), ensure_ascii=False),
                    json.dumps(trade.raw_response, sort_keys=True, separators=(",", ":"), ensure_ascii=False),
                    trade.created_at_ms,
                ),
            )
            self._conn.commit()
            return int(cursor.lastrowid)

    def get_last_trade_at_ms(self) -> int | None:
        with self._lock:
            row = self._conn.execute("SELECT MAX(created_at_ms) AS created_at_ms FROM trades").fetchone()
            if row is None or row["created_at_ms"] is None:
                return None
            return int(row["created_at_ms"])

    def get_last_signal_at_ms(self) -> int | None:
        with self._lock:
            row = self._conn.execute("SELECT MAX(received_at_ms) AS received_at_ms FROM signals").fetchone()
            if row is None or row["received_at_ms"] is None:
                return None
            return int(row["received_at_ms"])

    def update_signal_meta(self, nonce: str, *, meta: dict[str, Any]) -> None:
        with self._lock:
            row = self._conn.execute("SELECT payload_json FROM signals WHERE nonce = ?", (nonce,)).fetchone()
            if row is None:
                return
            try:
                payload = json.loads(row["payload_json"])
            except json.JSONDecodeError:
                payload = {}
            if not isinstance(payload, dict):
                payload = {}
            payload["tv_meta"] = meta
            self._conn.execute(
                "UPDATE signals SET payload_json = ?, updated_at_ms = ? WHERE nonce = ?",
                (
                    json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False),
                    utc_now_ms(),
                    nonce,
                ),
            )
            self._conn.commit()

    def merge_signal_payload(self, nonce: str, patch: dict[str, Any]) -> None:
        with self._lock:
            row = self._conn.execute("SELECT payload_json FROM signals WHERE nonce = ?", (nonce,)).fetchone()
            if row is None:
                return
            try:
                payload = json.loads(row["payload_json"])
            except json.JSONDecodeError:
                payload = {}
            if not isinstance(payload, dict):
                payload = {}
            payload.update(patch)
            self._conn.execute(
                "UPDATE signals SET payload_json = ?, updated_at_ms = ? WHERE nonce = ?",
                (
                    json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False),
                    utc_now_ms(),
                    nonce,
                ),
            )
            self._conn.commit()

    def list_signals(self, *, limit: int = 50) -> list[dict[str, Any]]:
        limit = max(1, min(limit, 200))
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT nonce, strategy, signal, symbol, timeframe, payload_json, status, reason,
                       received_at_ms, processed_at_ms
                FROM signals
                ORDER BY received_at_ms DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            return [dict(row) for row in rows]

    def list_trades(self, *, limit: int = 50) -> list[dict[str, Any]]:
        limit = max(1, min(limit, 200))
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT id, signal_nonce, strategy, signal, action, symbol, side, quantity,
                       reference_price, execution_price, order_id, status, pnl, created_at_ms,
                       raw_response_json
                FROM trades
                ORDER BY created_at_ms DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            return [dict(row) for row in rows]

    def add_event(
        self,
        *,
        level: str,
        source: str,
        message: str,
        payload: dict[str, Any] | None = None,
    ) -> int:
        created_at_ms = utc_now_ms()
        payload_json = json.dumps(payload or {}, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        with self._lock:
            cursor = self._conn.execute(
                """
                INSERT INTO events (level, source, message, payload_json, created_at_ms)
                VALUES (?, ?, ?, ?, ?)
                """,
                (level, source, message, payload_json, created_at_ms),
            )
            self._conn.commit()
            return int(cursor.lastrowid)

    def list_events(self, *, limit: int = 100, level: str | None = None) -> list[dict[str, Any]]:
        limit = max(1, min(limit, 500))
        with self._lock:
            if level:
                rows = self._conn.execute(
                    """
                    SELECT id, level, source, message, payload_json, created_at_ms
                    FROM events
                    WHERE level = ?
                    ORDER BY created_at_ms DESC, id DESC
                    LIMIT ?
                    """,
                    (level, limit),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    """
                    SELECT id, level, source, message, payload_json, created_at_ms
                    FROM events
                    ORDER BY created_at_ms DESC, id DESC
                    LIMIT ?
                    """,
                    (limit,),
                ).fetchall()
            return [dict(row) for row in rows]

    def ping(self) -> bool:
        with self._lock:
            row = self._conn.execute("SELECT 1 AS ok").fetchone()
            return row is not None and int(row["ok"]) == 1
