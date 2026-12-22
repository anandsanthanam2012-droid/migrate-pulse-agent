"""Unit and smoke tests for MigratePulse tools, validation, tracing, and memory."""

from __future__ import annotations

import json
import logging
from pathlib import Path

import pytest

from memory.delivery_memory import DeliveryMemory
from observability.tracing import set_trace_id, trace_tool
from tools import raid_tools, wave_tools


def test_get_wave_status_valid():
    resp = wave_tools.get_wave_status("W2")
    assert resp["status"] == "ok"
    assert resp["wave"]["wave_id"] == "W2"
    assert resp["wave"]["completion_pct"] > 0


def test_get_wave_status_invalid():
    resp = wave_tools.get_wave_status("W99")
    assert resp["status"] == "error"
    assert "Unknown wave_id" in resp["error"]


def test_check_exit_criteria_all_three_paths(monkeypatch: pytest.MonkeyPatch):
    assert wave_tools.check_exit_criteria("W1")["recommendation"] == "Go"
    assert wave_tools.check_exit_criteria("W2")["recommendation"] == "No-Go"

    # Mock a wave where only rollback_plan_tested is missing -> Conditional Go
    mock_wave = {
        "status": "ok",
        "wave": {
            "wave_id": "WM",
            "exit_criteria": {
                "schema_conversion_complete": True,
                "data_reconciliation_99_9_pct": True,
                "uat_signoff_complete": True,
                "rollback_plan_tested": False,
                "partner_runbook_delivered": True,
            },
        },
    }
    monkeypatch.setattr(wave_tools, "get_wave_status", lambda _: mock_wave)
    cond = wave_tools.check_exit_criteria("WM")
    assert cond["recommendation"] == "Conditional Go"
    assert cond["missing_criteria"] == ["rollback_plan_tested"]


def test_calculate_schedule_variance():
    w2 = wave_tools.calculate_schedule_variance("W2")
    assert w2["status"] == "ok"
    assert w2["variance_days"] == 14
    assert w2["is_delayed"] is True


def test_get_raid_log_filters_and_computed_overdue():
    resp = raid_tools.get_raid_log(
        wave_id="W2",
        severity="High",
        owner_contains="Stratos",
        as_of_date="2026-12-22",
    )
    assert resp["status"] == "ok"
    assert resp["count"] == 1
    assert resp["items"][0]["id"] == "RAID-101"
    assert resp["items"][0]["is_overdue"] is True

    not_yet_due = raid_tools.get_raid_log(wave_id="W2", severity="High", as_of_date="2026-12-10")
    assert not_yet_due["items"][0]["is_overdue"] is False

    invalid = raid_tools.get_raid_log(severity="Urgent")
    assert invalid["status"] == "error"
    assert "Invalid filter" in invalid["error"]

    bad_date = raid_tools.get_raid_log(as_of_date="not-a-date")
    assert bad_date["status"] == "error"
    assert "Invalid as_of_date" in bad_date["error"]


def test_log_action_item_and_gate_decision_isolated(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setenv("MEMORY_PATH", str(tmp_path / "isolated_mem.json"))

    bad_action = raid_tools.log_action_item("Stratos Systems", "Close RAID-101", "not-a-date")
    assert bad_action["status"] == "error"
    assert "Invalid action item" in bad_action["error"]

    ok_action = raid_tools.log_action_item("Stratos Systems", "Close RAID-101", "2026-12-23")
    assert ok_action["status"] == "ok"
    assert ok_action["action_item"]["id"] == "ACT-001"

    bad_gate = raid_tools.record_gate_decision("W99", "Go", "Should fail validation.")
    assert bad_gate["status"] == "error"
    assert "Invalid gate decision" in bad_gate["error"]

    ok_gate = raid_tools.record_gate_decision("W2", "No-Go", "Pending reconciliation & UAT.")
    assert ok_gate["status"] == "ok"
    assert ok_gate["decision"]["wave_id"] == "W2"


def test_preference_and_recall_tools_with_limit_clamping(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setenv("MEMORY_PATH", str(tmp_path / "prefs_mem.json"))

    assert raid_tools.update_executive_preference("", "x")["status"] == "error"
    updated = raid_tools.update_executive_preference("status_format", "Bullets")
    assert updated["status"] == "ok"
    assert raid_tools.get_executive_preferences()["preferences"]["status_format"] == "Bullets"

    for i in range(25):
        raid_tools.record_gate_decision("W2", "No-Go", f"Gate check #{i}")

    assert raid_tools.recall_recent_decisions(limit=0)["count"] == 1
    assert raid_tools.recall_recent_decisions(limit=50)["count"] == 20


def test_get_partner_slas():
    slas = raid_tools.get_partner_slas()
    assert slas["status"] == "ok"
    assert len(slas["data"]["slas"]) == 4


def test_trace_tool_emits_events_and_propagates_trace_id(caplog: pytest.LogCaptureFixture):
    @trace_tool("demo_ok_tool")
    def ok_tool(x: str) -> dict[str, str]:
        return {"status": "ok", "value": x}

    @trace_tool("demo_boom_tool")
    def boom_tool() -> dict[str, str]:
        raise RuntimeError("boom")

    set_trace_id("trace-xyz-999")
    with caplog.at_level(logging.INFO, logger="migrate_pulse"):
        assert ok_tool(x="secret")["status"] == "ok"
        assert boom_tool()["status"] == "error"

    events = [json.loads(r.getMessage()) for r in caplog.records]
    event_types = [e["event_type"] for e in events]
    assert "tool_start" in event_types
    assert "tool_end" in event_types
    assert "tool_error" in event_types
    assert all(e["trace_id"] == "trace-xyz-999" for e in events)
    # Raw argument value must be redacted
    assert "secret" not in caplog.text


def test_delivery_memory_persistence(tmp_path: Path):
    store = DeliveryMemory(path=tmp_path / "mem.json")
    store.set_preference("status_format", "RAG")
    assert store.get_preferences()["status_format"] == "RAG"

    decision = store.record_decision("W2", "No-Go", "Pending reconciliation & UAT.")
    assert decision["wave_id"] == "W2"
    assert len(store.list_recent_decisions()) == 1

    action = store.add_action_item("Stratos Systems", "Close RAID-101", "2026-12-23")
    assert action["id"] == "ACT-001"


def test_agent_root_smoke_import():
    pytest.importorskip("google.adk")
    import agent

    sub_names = {sa.name for sa in agent.root_agent.sub_agents}
    assert sub_names == {
        "raid_analyst_agent",
        "wave_readiness_agent",
        "steerco_brief_pipeline",
    }
