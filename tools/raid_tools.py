"""Typed tools for RAID log analysis, partner SLAs, and action item logging."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from memory.delivery_memory import DeliveryMemory
from observability.tracing import trace_tool

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def _load_json(filename: str) -> Any:
    with (DATA_DIR / filename).open("r", encoding="utf-8") as f:
        return json.load(f)


@trace_tool("get_raid_log")
def get_raid_log(
    wave_id: str | None = None,
    severity: str | None = None,
    owner_contains: str | None = None,
) -> dict[str, Any]:
    """Filter synthetic RAID items by wave, severity, or owner substring.

    Args:
        wave_id: Optional wave filter (e.g., 'W2').
        severity: Optional severity filter ('High', 'Medium', 'Low').
        owner_contains: Optional case-insensitive owner filter (e.g., 'Stratos').
    """
    items: list[dict[str, Any]] = _load_json("raid_log.json")
    if wave_id:
        items = [i for i in items if i["wave_id"].upper() == wave_id.strip().upper()]
    if severity:
        items = [i for i in items if i["severity"].lower() == severity.strip().lower()]
    if owner_contains:
        items = [i for i in items if owner_contains.strip().lower() in i["owner"].lower()]

    return {"status": "ok", "count": len(items), "items": items}


@trace_tool("get_partner_slas")
def get_partner_slas() -> dict[str, Any]:
    """Return current synthetic SI partner SLA metrics."""
    return {"status": "ok", "data": _load_json("partner_slas.json")}


@trace_tool("log_action_item")
def log_action_item(owner: str, description: str, due_date: str) -> dict[str, Any]:
    """Persist a follow-up action item in delivery memory.

    Args:
        owner: Person or team responsible for the action.
        description: Concise description of the follow-up.
        due_date: Target completion date in YYYY-MM-DD format.
    """
    if not owner.strip() or not description.strip():
        return {"status": "error", "error": "owner and description are required."}
    mem = DeliveryMemory()
    item = mem.add_action_item(owner.strip(), description.strip(), due_date.strip())
    return {"status": "ok", "action_item": item}


@trace_tool("record_gate_decision")
def record_gate_decision(wave_id: str, recommendation: str, rationale: str) -> dict[str, Any]:
    """Save a Go / Conditional Go / No-Go recommendation to delivery memory."""
    allowed = {"Go", "Conditional Go", "No-Go"}
    if recommendation not in allowed:
        return {
            "status": "error",
            "error": f"recommendation must be one of {sorted(allowed)}.",
        }
    mem = DeliveryMemory()
    entry = mem.record_decision(wave_id, recommendation, rationale)
    return {"status": "ok", "decision": entry}
