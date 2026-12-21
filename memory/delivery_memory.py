"""Lightweight persistent memory store for executive preferences and decisions."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_MEMORY_PATH = Path(__file__).resolve().parent.parent / "data" / "memory_store.json"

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
    """JSON-backed memory store for preferences, Go/No-Go decisions, and action items."""

    def __init__(self, path: Path | str = DEFAULT_MEMORY_PATH) -> None:
        self.path = Path(path)
        if not self.path.exists():
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self._write(DEFAULT_STATE)

    def _read(self) -> dict[str, Any]:
        with self.path.open("r", encoding="utf-8") as f:
            return json.load(f)

    def _write(self, data: dict[str, Any]) -> None:
        with self.path.open("w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)

    def get_preferences(self) -> dict[str, Any]:
        return self._read().get("executive_preferences", {})

    def set_preference(self, key: str, value: Any) -> dict[str, Any]:
        state = self._read()
        state.setdefault("executive_preferences", {})[key] = value
        self._write(state)
        return state["executive_preferences"]

    def record_decision(self, wave_id: str, recommendation: str, rationale: str) -> dict[str, Any]:
        state = self._read()
        entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "wave_id": wave_id.upper(),
            "recommendation": recommendation,
            "rationale": rationale,
        }
        state.setdefault("decisions", []).append(entry)
        self._write(state)
        return entry

    def add_action_item(self, owner: str, description: str, due_date: str) -> dict[str, Any]:
        state = self._read()
        item = {
            "id": f"ACT-{len(state.get('action_items', [])) + 1:03d}",
            "created_at": datetime.now(timezone.utc).isoformat(),
            "owner": owner,
            "description": description,
            "due_date": due_date,
            "status": "Open",
        }
        state.setdefault("action_items", []).append(item)
        self._write(state)
        return item

    def list_recent_decisions(self, limit: int = 5) -> list[dict[str, Any]]:
        return self._read().get("decisions", [])[-limit:]
