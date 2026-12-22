"""Unit tests for MigratePulse tools, Pydantic validation, tracing, and memory."""

from pathlib import Path

from memory.delivery_memory import DeliveryMemory
from observability.tracing import get_trace_id, set_trace_id
from tools.raid_tools import (
    get_partner_slas,
    get_raid_log,
    log_action_item,
    record_gate_decision,
)
from tools.wave_tools import (
    calculate_schedule_variance,
    check_exit_criteria,
    get_wave_status,
)


def test_get_wave_status_valid():
    resp = get_wave_status("W2")
    assert resp["status"] == "ok"
    assert resp["wave"]["wave_id"] == "W2"
    assert resp["wave"]["completion_pct"] > 0


def test_get_wave_status_invalid():
    resp = get_wave_status("W99")
    assert resp["status"] == "error"
    assert "Unknown wave_id" in resp["error"]


def test_check_exit_criteria_go_and_nogo():
    assert check_exit_criteria("W1")["recommendation"] == "Go"
    assert check_exit_criteria("W2")["recommendation"] == "No-Go"


def test_calculate_schedule_variance():
    w2 = calculate_schedule_variance("W2")
    assert w2["status"] == "ok"
    assert w2["variance_days"] == 14
    assert w2["is_delayed"] is True


def test_get_raid_log_filters_and_validation():
    high_partner = get_raid_log(wave_id="W2", severity="High", owner_contains="Stratos")
    assert high_partner["status"] == "ok"
    assert high_partner["count"] == 1
    assert high_partner["items"][0]["id"] == "RAID-101"

    invalid = get_raid_log(severity="Urgent")
    assert invalid["status"] == "error"
    assert "Invalid filter" in invalid["error"]


def test_log_action_item_rejects_bad_date():
    resp = log_action_item("Stratos Systems", "Close RAID-101", "not-a-date")
    assert resp["status"] == "error"
    assert "Invalid action item" in resp["error"]


def test_record_gate_decision_rejects_unknown_wave():
    resp = record_gate_decision("W99", "Go", "Should fail validation.")
    assert resp["status"] == "error"
    assert "Invalid gate decision" in resp["error"]


def test_get_partner_slas():
    slas = get_partner_slas()
    assert slas["status"] == "ok"
    assert len(slas["data"]["slas"]) == 4


def test_trace_id_propagation():
    set_trace_id("abc123trace")
    assert get_trace_id() == "abc123trace"


def test_delivery_memory_persistence(tmp_path: Path):
    store = DeliveryMemory(path=tmp_path / "mem.json")
    store.set_preference("status_format", "RAG")
    assert store.get_preferences()["status_format"] == "RAG"

    decision = store.record_decision("W2", "No-Go", "Pending reconciliation & UAT.")
    assert decision["wave_id"] == "W2"
    assert len(store.list_recent_decisions()) == 1

    action = store.add_action_item("Stratos Systems", "Close RAID-101", "2026-12-23")
    assert action["id"] == "ACT-001"
