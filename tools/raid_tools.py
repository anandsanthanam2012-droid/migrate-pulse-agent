"""Typed, Pydantic-validated tools for RAID logs, partner SLAs, and delivery memory."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from memory.delivery_memory import DeliveryMemory
from observability.tracing import trace_tool
from tools.schemas import ActionItemInput, GateDecisionInput, RaidFilterInput

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
NON_OVERDUE_STATUSES = {"closed", "validated"}


def _load_json(filename: str) -> Any:
    with (DATA_DIR / filename).open("r", encoding="utf-8") as f:
        return json.load(f)


def _compute_is_overdue(item: dict[str, Any], as_of: date) -> bool:
    due = date.fromisoformat(item["due_date"])
    status = str(item.get("status", "")).strip().lower()
    return due < as_of and status not in NON_OVERDUE_STATUSES


@trace_tool("get_raid_log")
def get_raid_log(
    wave_id: str | None = None,
    severity: str | None = None,
    owner_contains: str | None = None,
    as_of_date: str | None = None,
) -> dict[str, Any]:
    """Filter synthetic RAID items and compute is_overdue dynamically.

    Args:
        wave_id: Optional wave filter (e.g., 'W2').
        severity: Optional severity filter ('High', 'Medium', 'Low').
        owner_contains: Optional case-insensitive owner filter (e.g., 'Stratos').
        as_of_date: Optional YYYY-MM-DD reference date for overdue calculation (defaults to today).
    """
    try:
        params = RaidFilterInput(
            wave_id=wave_id,
            severity=severity.capitalize() if severity else None,  # type: ignore[arg-type]
            owner_contains=owner_contains,
        )
    except ValidationError as exc:
        return {"status": "error", "error": f"Invalid filter: {exc.errors()[0]['msg']}"}

    try:
        as_of = date.fromisoformat(as_of_date) if as_of_date else date.today()
    except ValueError:
        return {"status": "error", "error": "Invalid as_of_date. Expected YYYY-MM-DD format."}

    items: list[dict[str, Any]] = _load_json("raid_log.json")
    if params.wave_id:
        items = [i for i in items if i["wave_id"].upper() == params.wave_id]
    if params.severity:
        items = [i for i in items if i["severity"].lower() == params.severity.lower()]
    if params.owner_contains:
        needle = params.owner_contains.strip().lower()
        items = [i for i in items if needle in i["owner"].lower()]

    enriched = [{**item, "is_overdue": _compute_is_overdue(item, as_of)} for item in items]
    return {"status": "ok", "as_of_date": as_of.isoformat(), "count": len(enriched), "items": enriched}


@trace_tool("get_partner_slas")
def get_partner_slas() -> dict[str, Any]:
    """Return current synthetic SI partner SLA metrics."""
    return {"status": "ok", "data": _load_json("partner_slas.json")}


@trace_tool("log_action_item")
def log_action_item(owner: str, description: str, due_date: str) -> dict[str, Any]:
    """Persist a validated follow-up action item in delivery memory.

    Args:
        owner: Person or team responsible for the action.
        description: Concise description of the follow-up.
        due_date: Target completion date in YYYY-MM-DD format.
    """
    try:
        payload = ActionItemInput(owner=owner, description=description, due_date=due_date)  # type: ignore[arg-type]
    except ValidationError as exc:
        return {"status": "error", "error": f"Invalid action item: {exc.errors()[0]['msg']}"}

    mem = DeliveryMemory()
    item = mem.add_action_item(payload.owner, payload.description, payload.due_date.isoformat())
    return {"status": "ok", "action_item": item}


@trace_tool("record_gate_decision")
def record_gate_decision(wave_id: str, recommendation: str, rationale: str) -> dict[str, Any]:
    """Save a validated Go / Conditional Go / No-Go recommendation to delivery memory."""
    try:
        payload = GateDecisionInput(
            wave_id=wave_id,
            recommendation=recommendation,  # type: ignore[arg-type]
            rationale=rationale,
        )
    except ValidationError as exc:
        return {"status": "error", "error": f"Invalid gate decision: {exc.errors()[0]['msg']}"}

    mem = DeliveryMemory()
    entry = mem.record_decision(payload.wave_id, payload.recommendation, payload.rationale)
    return {"status": "ok", "decision": entry}


@trace_tool("get_executive_preferences")
def get_executive_preferences() -> dict[str, Any]:
    """Read current executive formatting and escalation preferences from memory."""
    return {"status": "ok", "preferences": DeliveryMemory().get_preferences()}


@trace_tool("update_executive_preference")
def update_executive_preference(key: str, value: str) -> dict[str, Any]:
    """Update a single executive preference in persistent delivery memory."""
    if not key.strip():
        return {"status": "error", "error": "Preference key must not be blank."}
    updated = DeliveryMemory().set_preference(key.strip(), value.strip())
    return {"status": "ok", "preferences": updated}


@trace_tool("recall_recent_decisions")
def recall_recent_decisions(limit: int = 5) -> dict[str, Any]:
    """Retrieve the most recent Go/No-Go gate decisions from delivery memory (limit clamped 1..20)."""
    safe_limit = max(1, min(limit, 20))
    decisions = DeliveryMemory().list_recent_decisions(limit=safe_limit)
    return {"status": "ok", "count": len(decisions), "decisions": decisions}
