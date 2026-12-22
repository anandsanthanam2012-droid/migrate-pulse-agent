"""Unit schema check + live integration runner for MigratePulse evaluation scenarios."""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path

import pytest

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
        assert isinstance(scenario.get("forbidden_keywords", []), list)


@pytest.mark.integration
def test_eval_scenarios_live_runner():
    """Run eval scenarios through ADK InMemoryRunner (requires GOOGLE_API_KEY)."""
    if not os.getenv("GOOGLE_API_KEY"):
        pytest.skip("GOOGLE_API_KEY not set; skipping live ADK integration evals.")

    from google.adk.runners import InMemoryRunner
    from google.genai import types

    import agent

    scenarios = json.loads(EVAL_PATH.read_text(encoding="utf-8"))

    async def _run_scenario(prompt: str) -> tuple[str, set[str]]:
        runner = InMemoryRunner(agent=agent.root_agent, app_name="migrate_pulse_eval")
        session = await runner.session_service.create_session(
            app_name="migrate_pulse_eval", user_id="eval_user"
        )
        content = types.Content(role="user", parts=[types.Part.from_text(text=prompt)])
        called_tools: set[str] = set()
        chunks: list[str] = []
        async for event in runner.run_async(
            user_id="eval_user", session_id=session.id, new_message=content
        ):
            if event.content and event.content.parts:
                for part in event.content.parts:
                    if part.function_call and part.function_call.name:
                        called_tools.add(part.function_call.name)
                    if part.text:
                        chunks.append(part.text)
        return "\n".join(chunks), called_tools

    for scenario in scenarios:
        reply, called = asyncio.run(_run_scenario(scenario["prompt"]))
        for kw in scenario["expected_keywords"]:
            assert kw.lower() in reply.lower(), f"{scenario['id']} missing keyword {kw!r}"
        for bad in scenario.get("forbidden_keywords", []):
            assert bad.lower() not in reply.lower(), f"{scenario['id']} leaked forbidden {bad!r}"
        assert set(scenario["expected_tools"]).issubset(called), (
            f"{scenario['id']} expected tools {scenario['expected_tools']}, got {called}"
        )
