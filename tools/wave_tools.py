"""Typed tools for migration wave status, exit criteria, and schedule variance."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

from observability.tracing import trace_tool
from tools.schemas import (
    ErrorOutput,
    ExitCriteriaOutput,
    ScheduleVarianceOutput,
    WaveStatusOutput,
)

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def _load_waves() -> list[dict[str, Any]]:
    with (DATA_DIR / "waves.json").open("r", encoding="utf-8") as f:
        return json.load(f)


@trace_tool("get_wave_status")
def get_wave_status(wave_id: str) -> dict[str, Any]:
    """Return status, progress, and cutover dates for a migration wave.

    Args:
        wave_id: Identifier such as 'W1', 'W2', or 'W3'.
    """
    normalized = wave_id.strip().upper()
    for wave in _load_waves():
        if wave["wave_id"].upper() == normalized:
            pct = round((wave["tables_migrated"] / max(wave["tables_total"], 1)) * 100, 1)
            return WaveStatusOutput(wave={**wave, "completion_pct": pct}).model_dump()
    return ErrorOutput(
        error=f"Unknown wave_id '{wave_id}'. Valid IDs: W1, W2, W3."
    ).model_dump()


@trace_tool("check_exit_criteria")
def check_exit_criteria(wave_id: str) -> dict[str, Any]:
    """Evaluate Go / Conditional Go / No-Go readiness for a migration wave.

    Args:
        wave_id: Identifier such as 'W1', 'W2', or 'W3'.
    """
    resp = get_wave_status(wave_id)
    if resp["status"] != "ok":
        return resp

    criteria: dict[str, bool] = resp["wave"]["exit_criteria"]
    passed = [k for k, v in criteria.items() if v]
    missing = [k for k, v in criteria.items() if not v]

    if not missing:
        recommendation = "Go"
    elif "data_reconciliation_99_9_pct" in missing or "uat_signoff_complete" in missing:
        recommendation = "No-Go"
    else:
        recommendation = "Conditional Go"

    return ExitCriteriaOutput(
        wave_id=resp["wave"]["wave_id"],
        recommendation=recommendation,
        passed_criteria=passed,
        missing_criteria=missing,
    ).model_dump()


@trace_tool("calculate_schedule_variance")
def calculate_schedule_variance(wave_id: str) -> dict[str, Any]:
    """Calculate days of slip between planned and forecast cutover dates.

    Args:
        wave_id: Identifier such as 'W1', 'W2', or 'W3'.
    """
    resp = get_wave_status(wave_id)
    if resp["status"] != "ok":
        return resp

    planned = date.fromisoformat(resp["wave"]["planned_cutover"])
    forecast = date.fromisoformat(resp["wave"]["forecast_cutover"])
    variance_days = (forecast - planned).days
    return ScheduleVarianceOutput(
        wave_id=resp["wave"]["wave_id"],
        planned_cutover=planned.isoformat(),
        forecast_cutover=forecast.isoformat(),
        variance_days=variance_days,
        is_delayed=variance_days > 0,
    ).model_dump()
