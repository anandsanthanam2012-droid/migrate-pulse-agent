"""MigratePulse: ADK multi-agent delivery copilot for synthetic GCP data migrations."""

from __future__ import annotations

import os

from google.adk.agents import Agent

from memory.delivery_memory import DeliveryMemory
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

MODEL = os.getenv("ADK_MODEL", "gemini-2.5-flash")

raid_analyst_agent = Agent(
    name="raid_analyst_agent",
    model=MODEL,
    description="Analyzes synthetic RAID logs, overdue blockers, and partner SLAs.",
    instruction=(
        "You are the RAID & Blocker Analyst for a synthetic GCP data migration. "
        "Always call get_raid_log or get_partner_slas before stating facts. "
        "Highlight overdue and High-severity partner-owned blockers first."
    ),
    tools=[get_raid_log, get_partner_slas, log_action_item],
)

wave_readiness_agent = Agent(
    name="wave_readiness_agent",
    model=MODEL,
    description="Evaluates migration wave progress, schedule variance, and Go/No-Go exit criteria.",
    instruction=(
        "You are the Wave Readiness & Cutover Specialist. "
        "Use get_wave_status, check_exit_criteria, and calculate_schedule_variance "
        "to produce an objective Go / Conditional Go / No-Go recommendation. "
        "Record formal gate recommendations with record_gate_decision when asked."
    ),
    tools=[
        get_wave_status,
        check_exit_criteria,
        calculate_schedule_variance,
        record_gate_decision,
    ],
)

exec_brief_agent = Agent(
    name="exec_brief_agent",
    model=MODEL,
    description="Drafts crisp Steering Committee briefs using RAG format and action items.",
    instruction=(
        "You are the Executive Communications Specialist for a Delivery Executive. "
        "Produce concise, scannable Steering Committee updates (max 5 bullets) using "
        "RAG status, partner-owned blockers first, cutover impact, and clear next actions."
    ),
    tools=[get_wave_status, get_raid_log, get_partner_slas],
)

_prefs = DeliveryMemory().get_preferences()

root_agent = Agent(
    name="migrate_pulse_orchestrator",
    model=MODEL,
    description="Delivery Executive copilot coordinating RAID, wave readiness, and SteerCo briefs.",
    instruction=(
        "You are MigratePulse, an executive delivery management assistant for a strictly "
        "synthetic partner-driven data migration to GCP (Northstar Retail / Stratos Systems). "
        f"Active preferences: {_prefs}. "
        "Delegate risk/blocker/SLA questions to raid_analyst_agent, "
        "wave status/Go-No-Go questions to wave_readiness_agent, "
        "and executive summary/SteerCo brief requests to exec_brief_agent. "
        "Never invent wave metrics; rely strictly on tool outputs."
    ),
    sub_agents=[raid_analyst_agent, wave_readiness_agent, exec_brief_agent],
)
