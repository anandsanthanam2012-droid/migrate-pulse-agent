"""Typed, Pydantic-validated tools for RAID logs, partner SLAs, HITL gates, and memory."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from memory.delivery_memory import DeliveryMemory
from observability.tracing import trace_tool
from orchestration.guardrails import build_hitl_approval_request
from tools.schemas import (
    ActionItemInput,
    ActionItemOutput,
    ApprovalRequiredOutput,
    ErrorOutput,
    GateDecisionInput,
    GateDecisionOutput,
    PartnerSlasOutput,
    PreferencesOutput,
    RaidFilterInput,
    RaidLogOutput,
    RecentDecisionsOutput,
)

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
        return ErrorOutput(error=f"Invalid filter: {exc.errors()[0]['msg']}").model_dump()

    try:
        as_of = date.fromisoformat(as_of_date) if as_of_date else date.today()
    except ValueError:
        return ErrorOutput(
            error="Invalid as_of_date. Expected YYYY-MM-DD format."
        ).model_dump()

    items: list[dict[str, Any]] = _load_json("raid_log.json")
    if params.wave_id:
        items = [i for i in items if i["wave_id"].upper() == params.wave_id]
    if params.severity:
        items = [i for i in items if i["severity"].lower() == params.severity.lower()]
    if params.owner_contains:
        needle = params.owner_contains.strip().lower()
        items = [i for i in items if needle in i["owner"].lower()]

    enriched = [{**item, "is_overdue": _compute_is_overdue(item, as_of)} for item in items]
    return RaidLogOutput(
        as_of_date=as_of.isoformat(), count=len(enriched), items=enriched
    ).model_dump()


@trace_tool("get_partner_slas")
def get_partner_slas() -> dict[str, Any]:
    """Return current synthetic SI partner SLA metrics."""
    return PartnerSlasOutput(data=_load_json("partner_slas.json")).model_dump()


@trace_tool("log_action_item")
def log_action_item(
    owner: str,
    description: str,
    due_date: str,
    approved: bool = False,
) -> dict[str, Any]:
    """Persist a validated follow-up action item in SQLite memory (HITL-gated).

    Args:
        owner: Person or team responsible for the action.
        description: Concise description of the follow-up.
        due_date: Target completion date in YYYY-MM-DD format.
        approved: Set True only after explicit human approval.
    """
    try:
        payload = ActionItemInput(owner=owner, description=description, due_date=due_date)  # type: ignore[arg-type]
    except ValidationError as exc:
        return ErrorOutput(error=f"Invalid action item: {exc.errors()[0]['msg']}").model_dump()

    if not approved:
        return ApprovalRequiredOutput(
            message="Logging a persistent action item requires explicit human approval.",
            approval_request=build_hitl_approval_request(
                action="log_action_item",
                summary=f"Create action item for {payload.owner} due {payload.due_date.isoformat()}.",
                payload={
                    "owner": payload.owner,
                    "due_date": payload.due_date.isoformat(),
                    "description": payload.description,
                },
            ),
        ).model_dump()

    mem = DeliveryMemory()
    item = mem.add_action_item(payload.owner, payload.description, payload.due_date.isoformat())
    return ActionItemOutput(action_item=item).model_dump()


@trace_tool("record_gate_decision")
def record_gate_decision(
    wave_id: str,
    recommendation: str,
    rationale: str,
    approved: bool = False,
) -> dict[str, Any]:
    """Save a validated Go / Conditional Go / No-Go recommendation to SQLite memory (HITL-gated)."""
    try:
        payload = GateDecisionInput(
            wave_id=wave_id,
            recommendation=recommendation,  # type: ignore[arg-type]
            rationale=rationale,
        )
    except ValidationError as exc:
        return ErrorOutput(error=f"Invalid gate decision: {exc.errors()[0]['msg']}").model_dump()

    if not approved:
        return ApprovalRequiredOutput(
            message="Recording a formal Go/No-Go gate decision requires explicit human approval.",
            approval_request=build_hitl_approval_request(
                action="record_gate_decision",
                summary=f"Record '{payload.recommendation}' decision for wave {payload.wave_id}.",
                payload={
                    "wave_id": payload.wave_id,
                    "recommendation": payload.recommendation,
                    "rationale": payload.rationale,
                },
            ),
        ).model_dump()

    mem = DeliveryMemory()
    entry = mem.record_decision(payload.wave_id, payload.recommendation, payload.rationale)
    return GateDecisionOutput(decision=entry).model_dump()


@trace_tool("get_executive_preferences")
def get_executive_preferences() -> dict[str, Any]:
    """Read current executive formatting and escalation preferences from memory."""
    return PreferencesOutput(preferences=DeliveryMemory().get_preferences()).model_dump()


@trace_tool("update_executive_preference")
def update_executive_preference(key: str, value: str) -> dict[str, Any]:
    """Update a single executive preference in persistent SQLite delivery memory."""
    if not key.strip():
        return ErrorOutput(error="Preference key must not be blank.").model_dump()
    updated = DeliveryMemory().set_preference(key.strip(), value.strip())
    return PreferencesOutput(preferences=updated).model_dump()


@trace_tool("recall_recent_decisions")
def recall_recent_decisions(limit: int = 5) -> dict[str, Any]:
    """Retrieve the most recent Go/No-Go gate decisions from delivery memory (limit clamped 1..20)."""
    safe_limit = max(1, min(limit, 20))
    decisions = DeliveryMemory().list_recent_decisions(limit=safe_limit)
    return RecentDecisionsOutput(count=len(decisions), decisions=decisions).model_dump()
