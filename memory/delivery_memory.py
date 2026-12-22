"""Persistent SQLite memory store with WAL mode, active PII scrubbing, and async writes."""

from __future__ import annotations

import asyncio
import json
import os
import sqlite3
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from observability.pii import scrub_pii, scrub_text

_DB_LOCK = threading.Lock()


def resolve_default_memory_path() -> Path:
    """Resolve memory DB path from MEMORY_PATH env var, Cloud Run /tmp, or local data/."""
    env_path = os.getenv("MEMORY_PATH")
    if env_path:
        return Path(env_path)
    if os.getenv("K_SERVICE"):
        return Path("/tmp/migrate_pulse_memory.db")
    return Path(__file__).resolve().parent.parent / "data" / "memory_store.db"


DEFAULT_MEMORY_PATH = resolve_default_memory_path()

DEFAULT_PREFERENCES: dict[str, Any] = {
    "highlight_partner_blockers_first": True,
    "status_format": "RAG",
    "audience_default": "Steering Committee",
}


class DeliveryMemory:
    """SQLite-backed, thread-safe memory store with active PII redaction and async APIs."""

    def __init__(self, path: Path | str | None = None) -> None:
        self.path = Path(path) if path is not None else resolve_default_memory_path()
        self._pending_tasks: set[asyncio.Task[Any]] = set()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.path), timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        return conn

    def _init_schema(self) -> None:
        with _DB_LOCK, self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS preferences (
                    key TEXT PRIMARY KEY,
                    value_json TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS decisions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    wave_id TEXT NOT NULL,
                    recommendation TEXT NOT NULL,
                    rationale TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS action_items (
                    id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    owner TEXT NOT NULL,
                    description TEXT NOT NULL,
                    due_date TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'Open'
                );
                CREATE INDEX IF NOT EXISTS idx_decisions_wave ON decisions(wave_id);
                """
            )
            for k, v in DEFAULT_PREFERENCES.items():
                conn.execute(
                    "INSERT OR IGNORE INTO preferences (key, value_json) VALUES (?, ?)",
                    (k, json.dumps(v)),
                )

    def get_preferences(self) -> dict[str, Any]:
        with _DB_LOCK, self._connect() as conn:
            rows = conn.execute("SELECT key, value_json FROM preferences").fetchall()
            return {r["key"]: json.loads(r["value_json"]) for r in rows}

    def set_preference(self, key: str, value: Any) -> dict[str, Any]:
        clean_key = scrub_text(key.strip())
        clean_val = scrub_pii(value, key_name=clean_key)
        with _DB_LOCK, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO preferences (key, value_json) VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value_json=excluded.value_json
                """,
                (clean_key, json.dumps(clean_val)),
            )
            rows = conn.execute("SELECT key, value_json FROM preferences").fetchall()
            return {r["key"]: json.loads(r["value_json"]) for r in rows}

    def record_decision(self, wave_id: str, recommendation: str, rationale: str) -> dict[str, Any]:
        entry = {
            "timestamp": datetime.now(UTC).isoformat(),
            "wave_id": wave_id.upper(),
            "recommendation": scrub_text(recommendation),
            "rationale": scrub_text(rationale),
        }
        with _DB_LOCK, self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO decisions (timestamp, wave_id, recommendation, rationale)
                VALUES (?, ?, ?, ?)
                """,
                (
                    entry["timestamp"],
                    entry["wave_id"],
                    entry["recommendation"],
                    entry["rationale"],
                ),
            )
            entry["id"] = cur.lastrowid
        return entry

    def add_action_item(self, owner: str, description: str, due_date: str) -> dict[str, Any]:
        with _DB_LOCK, self._connect() as conn:
            count = conn.execute("SELECT COUNT(*) FROM action_items").fetchone()[0]
            item = {
                "id": f"ACT-{count + 1:03d}",
                "created_at": datetime.now(UTC).isoformat(),
                "owner": scrub_text(owner),
                "description": scrub_text(description),
                "due_date": due_date,
                "status": "Open",
            }
            conn.execute(
                """
                INSERT INTO action_items (id, created_at, owner, description, due_date, status)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    item["id"],
                    item["created_at"],
                    item["owner"],
                    item["description"],
                    item["due_date"],
                    item["status"],
                ),
            )
        return item

    def list_recent_decisions(self, limit: int = 5) -> list[dict[str, Any]]:
        with _DB_LOCK, self._connect() as conn:
            rows = conn.execute(
                "SELECT timestamp, wave_id, recommendation, rationale FROM decisions ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [dict(r) for r in reversed(rows)]

    # --- Async background write helpers ---

    async def set_preference_async(self, key: str, value: Any) -> dict[str, Any]:
        return await asyncio.to_thread(self.set_preference, key, value)

    async def record_decision_async(
        self, wave_id: str, recommendation: str, rationale: str
    ) -> dict[str, Any]:
        return await asyncio.to_thread(self.record_decision, wave_id, recommendation, rationale)

    async def add_action_item_async(
        self, owner: str, description: str, due_date: str
    ) -> dict[str, Any]:
        return await asyncio.to_thread(self.add_action_item, owner, description, due_date)

    def enqueue_decision(
        self, wave_id: str, recommendation: str, rationale: str
    ) -> asyncio.Task[dict[str, Any]]:
        task = asyncio.create_task(self.record_decision_async(wave_id, recommendation, rationale))
        self._pending_tasks.add(task)
        task.add_done_callback(self._pending_tasks.discard)
        return task

    async def flush(self) -> None:
        if self._pending_tasks:
            await asyncio.gather(*list(self._pending_tasks), return_exceptions=False)
