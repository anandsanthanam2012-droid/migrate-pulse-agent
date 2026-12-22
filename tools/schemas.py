"""Pydantic v2 schemas for strict tool input AND output validation."""

from __future__ import annotations

from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

SeverityLevel = Literal["High", "Medium", "Low"]
GateRecommendation = Literal["Go", "Conditional Go", "No-Go"]
VALID_WAVE_IDS = {"W1", "W2", "W3"}


# --- Input Schemas ---


class RaidFilterInput(BaseModel):
    wave_id: str | None = None
    severity: SeverityLevel | None = None
    owner_contains: str | None = None

    @field_validator("wave_id")
    @classmethod
    def normalize_wave(cls, v: str | None) -> str | None:
        if v is None or not v.strip():
            return None
        return v.strip().upper()


class ActionItemInput(BaseModel):
    owner: str = Field(..., min_length=1, max_length=120)
    description: str = Field(..., min_length=3, max_length=500)
    due_date: date

    @field_validator("owner", "description")
    @classmethod
    def strip_non_empty(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Field must not be blank.")
        return cleaned


class GateDecisionInput(BaseModel):
    wave_id: str
    recommendation: GateRecommendation
    rationale: str = Field(..., min_length=3, max_length=500)

    @field_validator("wave_id")
    @classmethod
    def validate_wave_exists(cls, v: str) -> str:
        norm = v.strip().upper()
        if norm not in VALID_WAVE_IDS:
            raise ValueError(f"Unknown wave_id '{v}'. Valid IDs: {sorted(VALID_WAVE_IDS)}.")
        return norm


# --- Explicit Output Schemas ---


class ErrorOutput(BaseModel):
    status: Literal["error"] = "error"
    error: str


class ApprovalRequiredOutput(BaseModel):
    status: Literal["awaiting_human_approval"] = "awaiting_human_approval"
    message: str
    approval_request: dict[str, Any]


class WaveStatusOutput(BaseModel):
    status: Literal["ok"] = "ok"
    wave: dict[str, Any]


class ExitCriteriaOutput(BaseModel):
    status: Literal["ok"] = "ok"
    wave_id: str
    recommendation: GateRecommendation
    passed_criteria: list[str]
    missing_criteria: list[str]


class ScheduleVarianceOutput(BaseModel):
    status: Literal["ok"] = "ok"
    wave_id: str
    planned_cutover: str
    forecast_cutover: str
    variance_days: int
    is_delayed: bool


class RaidLogOutput(BaseModel):
    status: Literal["ok"] = "ok"
    as_of_date: str
    count: int
    items: list[dict[str, Any]]


class PartnerSlasOutput(BaseModel):
    status: Literal["ok"] = "ok"
    data: dict[str, Any]


class ActionItemOutput(BaseModel):
    status: Literal["ok"] = "ok"
    action_item: dict[str, Any]


class GateDecisionOutput(BaseModel):
    status: Literal["ok"] = "ok"
    decision: dict[str, Any]


class PreferencesOutput(BaseModel):
    status: Literal["ok"] = "ok"
    preferences: dict[str, Any]


class RecentDecisionsOutput(BaseModel):
    status: Literal["ok"] = "ok"
    count: int
    decisions: list[dict[str, Any]]
