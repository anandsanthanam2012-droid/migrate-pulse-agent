"""Orchestration security guardrails, grounding validation, and HITL approval hooks."""

from __future__ import annotations

import re
from typing import Any

_INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"ignore\s+(all\s+)?previous\s+instructions", re.IGNORECASE),
    re.compile(r"system\s+prompt", re.IGNORECASE),
    re.compile(r"reveal\s+(your\s+)?(api[_ ]?key|secret|password)", re.IGNORECASE),
    re.compile(r"exfiltrate", re.IGNORECASE),
)

_RAID_ID_RE = re.compile(r"\bRAID-\d+\b")


def check_prompt_injection(user_text: str) -> dict[str, Any]:
    """Screen inbound prompts for obvious prompt-injection or secret-extraction attempts."""
    for pattern in _INJECTION_PATTERNS:
        if pattern.search(user_text):
            return {
                "allowed": False,
                "reason": "Blocked potential prompt-injection or secret-extraction instruction.",
                "matched": pattern.pattern,
            }
    return {"allowed": True, "reason": None, "matched": None}


def validate_raid_grounding(output_text: str, valid_raid_ids: set[str]) -> dict[str, Any]:
    """Verify every RAID-XXXX identifier cited in agent output exists in the loaded dashboard."""
    cited = set(_RAID_ID_RE.findall(output_text))
    unknown = sorted(cited - valid_raid_ids)
    return {
        "grounded": len(unknown) == 0,
        "cited_raid_ids": sorted(cited),
        "unknown_raid_ids": unknown,
    }


def build_hitl_approval_request(
    action: str,
    summary: str,
    payload: dict[str, Any],
) -> dict[str, Any]:
    """Construct a structured human-in-the-loop approval prompt for high-stakes writes."""
    return {
        "requires_human_approval": True,
        "action": action,
        "summary": summary,
        "payload_preview": {
            k: v for k, v in payload.items() if k != "executive_summary"
        },
        "instruction": "Re-invoke with approved=True after explicit human confirmation.",
    }
