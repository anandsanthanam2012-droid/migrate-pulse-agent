# MigratePulse — Synthetic GCP Data Migration Delivery Agent

> **Synthetic Project:** All client names (*Northstar Retail*), SI partner names (*Stratos Systems*), wave metrics, RAID logs, and SLAs are 100% invented for educational and assessment purposes. No real customer, internal, or credential data is included.

## Problem Statement

Large partner-driven data migrations to GCP (e.g., legacy on-prem EDW → BigQuery) often stall when wave readiness checks, RAID logs, and partner SLAs live in disconnected spreadsheets. **MigratePulse** is a multi-agent Delivery Executive copilot built with Google's **Agent Development Kit (ADK)** that synthesizes migration readiness, flags overdue partner blockers, tracks executive preferences, and drafts Steering Committee briefs.

## Architecture

```mermaid
flowchart TD
    DE["Delivery Executive"] --> Coord["migrate_pulse_orchestrator (LLM Manager)"]
    Coord --> Risk["raid_analyst_agent"]
    Coord --> Wave["wave_readiness_agent"]
    Coord --> Seq["steerco_brief_pipeline (SequentialAgent)"]
    Seq --> S1["1. Risk Scan (output_key: risk_summary)"]
    S1 --> S2["2. Wave Readiness (output_key: readiness_summary)"]
    S2 --> S3["3. Brief Synthesis (RAG, <=5 bullets)"]
    Coord --> Mem["DeliveryMemory (dynamic tools)"]
```
## Multi-Agent Pattern – Agent Architectures

| Pattern | Role in MigratePulse | Why It Fits | 
| ----- | ----- | ----- | 
| **LLM-as-a-Manager (Implemented)** | `migrate_pulse_orchestrator` delegates to `raid_analyst_agent`, `wave_readiness_agent`, and `exec_brief_agent` | Executive queries are unpredictable (e.g., ad-hoc risk triage vs. Go/No-Go checks), so dynamic routing avoids forcing one rigid pipeline. | 
| **Parallel Workflow (Planned)** | Run RAID scan, SLA check, and wave readiness checks concurrently | Each data source (`raid_log.json`, `partner_slas.json`, `waves.json`) is independent—running them in parallel cuts latency before briefing synthesis. | 
| **Sequential Workflow (Planned)** | *Analyze Risks → Check Exit Criteria → Draft SteerCo Brief* | Formal weekly SteerCo preparation follows a strict assembly-line order where each step depends on the previous step's output. | 
| **Loop Workflow (Planned)** | *Draft Exec Brief → Critique (RAG, ≤5 bullets, partner blockers first) → Refine* | Ensures executive comms meet strict brevity and formatting standards before reaching the Steering Committee. | 

## Multi-Agent Pattern – Agent Architectures

| Pattern | Role in MigratePulse | Why It Fits |
| :--- | :--- | :--- |
| **LLM-as-a-Manager (Implemented)** | `migrate_pulse_orchestrator` delegates to `raid_analyst_agent`, `wave_readiness_agent`, and `steerco_brief_pipeline` | Executive queries are unpredictable (e.g., ad-hoc risk triage vs. Go/No-Go checks), so dynamic routing avoids forcing one rigid pipeline. |
| **Sequential Workflow (Implemented)** | `steerco_brief_pipeline`: *Risk Scan → Wave Readiness → Brief Synthesis* via ADK `output_key` state passing | Formal weekly SteerCo preparation follows a strict assembly-line order where each step consumes the previous step's structured output. |
| **Parallel Workflow (Planned)** | Run RAID scan, SLA check, and wave readiness checks concurrently | Each data source (`raid_log.json`, `partner_slas.json`, `waves.json`) is independent—running them in parallel cuts latency before briefing synthesis. |
| **Loop Workflow (Planned)** | *Draft Exec Brief → Critique (RAG, ≤5 bullets, partner blockers first) → Refine* | Ensures executive comms meet strict brevity and formatting standards before reaching the Steering Committee. |

## Quick Start

```bash
python -m venv .venv && source .venv/bin/activate
pip install ".[dev]"
cp .env.example .env   # add your own API key (never commit .env)
adk web .
```

## Deployment Target
Designed as a stateless-friendly containerized ADK service (`Dockerfile` runs as non-root `appuser` with a `HEALTHCHECK`) ready for **Cloud Run** or **Vertex AI Agent Engine**.

## Testing & Observability

- **Run unit & eval scenario tests:** `pytest -v`
- **Lint:** `ruff check .`
- **Evaluation scenarios:** `tests/eval_scenarios.json` (validated in CI by `tests/test_eval_scenarios.py`)
- **Tracing & Callbacks:** Every tool uses `@trace_tool` with `contextvars`-propagated `trace_id` and argument redaction; agents attach ADK `before_agent_callback`, `after_agent_callback`, and `after_model_callback` (`observability/tracing.py`).

## Example Prompts

1. *"Give me a Go/No-Go readiness check for Wave 2 including schedule variance."*
2. *"List all High severity partner-owned blockers and current SLA breaches."*
3. *"Draft a 5-bullet Steering Committee update for Wave 2 highlighting partner blockers first."*
