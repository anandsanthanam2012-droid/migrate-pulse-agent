"""Thread-safe, configurable persistent memory store for executive preferences and decisions."""

from __future__ import annotations

import json
import os
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_FILE_LOCK = threading.Lock()


def resolve_default_memory_path() -> Path:
    """Resolve memory file path from MEMORY_PATH env var, Cloud Run /tmp, or local data/."""
    env_path = os.getenv("MEMORY_PATH")
    if env_path:
        return Path(env_path)
    if os.getenv("K_SERVICE"):
        return Path("/tmp/migrate_pulse_memory.json")
    return Path(__file__).resolve().parent.parent / "data" / "memory_store.json"


DEFAULT_MEMORY_PATH = resolve_default_memory_path()

DEFAULT_STATE: dict[str, Any] = {
    "executive_preferences": {
        "highlight_partner_blockers_first": True,
        "status_format": "RAG",
        "audience_default": "Steering Committee",
    },
    "decisions": [],
    "action_items": [],
}


class DeliveryMemory:
    """JSON-backed, thread-safe memory store with atomic writes."""

    def __init__(self, path: Path | str | None = None) -> None:
        self.path = Path(path) if path is not None else resolve_default_memory_path()
        with _FILE_LOCK:
            if not self.path.exists():
                self.path.parent.mkdir(parents=True, exist_ok=True)
                self._write_unlocked(DEFAULT_STATE)

    def _read_unlocked(self) -> dict[str, Any]:
        with self.path.open("r", encoding="utf-8") as f:
            return json.load(f)

    def _write_unlocked(self, data: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(dir=self.path.parent, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
            os.replace(tmp_name, self.path)
        finally:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)

    def get_preferences(self) -> dict[str, Any]:
        with _FILE_LOCK:
            return self._read_unlocked().get("executive_preferences", {})

    def set_preference(self, key: str, value: Any) -> dict[str, Any]:
        with _FILE_LOCK:
            state = self._read_unlocked()
            state.setdefault("executive_preferences", {})[key] = value
            self._write_unlocked(state)
            return state["executive_preferences"]

    def record_decision(self, wave_id: str, recommendation: str, rationale: str) -> dict[str, Any]:
        with _FILE_LOCK:
            state = self._read_unlocked()
            entry = {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "wave_id": wave_id.upper(),
                "recommendation": recommendation,
                "rationale": rationale,
            }
            state.setdefault("decisions", []).append(entry)
            self._write_unlocked(state)
            return entry

    def add_action_item(self, owner: str, description: str, due_date: str) -> dict[str, Any]:
        with _FILE_LOCK:
            state = self._read_unlocked()
            item = {
                "id": f"ACT-{len(state.get('action_items', [])) + 1:03d}",
                "created_at": datetime.now(timezone.utc).isoformat(),
                "owner": owner,
                "description": description,
                "due_date": due_date,
                "status": "Open",
            }
            state.setdefault("action_items", []).append(item)
            self._write_unlocked(state)
            return item

    def list_recent_decisions(self, limit: int = 5) -> list[dict[str, Any]]:
        with _FILE_LOCK:
            return self._read_unlocked().get("decisions", [])[-limit:]
