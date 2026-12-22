"""Automated CI check that validates evaluation scenarios against known tools & agents."""

import json
from pathlib import Path

EVAL_PATH = Path(__file__).resolve().parent / "eval_scenarios.json"
KNOWN_SUB_AGENTS = {
    "raid_analyst_agent",
    "wave_readiness_agent",
    "steerco_brief_pipeline",
}
KNOWN_TOOLS = {
    "get_wave_status",
    "check_exit_criteria",
    "calculate_schedule_variance",
    "get_raid_log",
    "get_partner_slas",
    "log_action_item",
    "record_gate_decision",
    "get_executive_preferences",
    "update_executive_preference",
    "recall_recent_decisions",
}


def test_eval_scenarios_structure_and_references():
    scenarios = json.loads(EVAL_PATH.read_text(encoding="utf-8"))
    assert len(scenarios) >= 3

    for scenario in scenarios:
        assert scenario["id"]
        assert scenario["prompt"]
        assert scenario["expected_sub_agent"] in KNOWN_SUB_AGENTS
        assert set(scenario["expected_tools"]).issubset(KNOWN_TOOLS)
        assert len(scenario["expected_keywords"]) >= 1
