"""Pydantic schemas for strict tool input validation."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, field_validator

SeverityLevel = Literal["High", "Medium", "Low"]
GateRecommendation = Literal["Go", "Conditional Go", "No-Go"]
VALID_WAVE_IDS = {"W1", "W2", "W3"}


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
