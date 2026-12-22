"""Shared active PII scrubbing used by both observability logs and memory storage."""

from __future__ import annotations

import re
from typing import Any

_SENSITIVE_KEY_RE = re.compile(
    r"(password|passwd|secret|token|api[_-]?key|auth|credential|ssn|email|phone|mobile)",
    re.IGNORECASE,
)

_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), "[REDACTED_EMAIL]"),
    (re.compile(r"\b(?:\+?1[-.\s]?)?(?:\(?\d{3}\)?[-.\s]?)\d{3}[-.\s]?\d{4}\b"), "[REDACTED_PHONE]"),
    (re.compile(r"\b\d{3}-\d{2}-\d{4}\b"), "[REDACTED_SSN]"),
    (re.compile(r"\bAIza[0-9A-Za-z\-_]{20,}\b"), "[REDACTED_API_KEY]"),
    (re.compile(r"\bsk-[A-Za-z0-9]{20,}\b"), "[REDACTED_API_KEY]"),
    (re.compile(r"\bEMP[-_]?\d{5,8}\b", re.IGNORECASE), "[REDACTED_EMP_ID]"),
)


def scrub_text(value: str) -> str:
    """Replace sensitive patterns inside arbitrary text with typed placeholders."""
    redacted = value
    for pattern, replacement in _PATTERNS:
        redacted = pattern.sub(replacement, redacted)
    return redacted


def scrub_pii(data: Any, *, key_name: str | None = None) -> Any:
    """Recursively scrub PII from strings, dicts, lists, tuples, and Pydantic models."""
    if key_name and _SENSITIVE_KEY_RE.search(key_name):
        return "[REDACTED_FIELD]"

    if hasattr(data, "model_dump"):
        return scrub_pii(data.model_dump())

    if isinstance(data, str):
        return scrub_text(data)

    if isinstance(data, dict):
        return {k: scrub_pii(v, key_name=str(k)) for k, v in data.items()}

    if isinstance(data, list):
        return [scrub_pii(item) for item in data]

    if isinstance(data, tuple):
        return [scrub_pii(item) for item in data]

    return data
