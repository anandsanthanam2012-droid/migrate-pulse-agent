"""Context bloat management and rolling compaction for session histories and tool payloads."""

from __future__ import annotations

from typing import Any


def truncate_payload(payload: Any, max_chars: int = 8000) -> Any:
    """Cap oversized tool payloads so large dashboard blocks never bloat LLM context."""
    text = str(payload)
    if len(text) <= max_chars:
        return payload
    if isinstance(payload, dict):
        compact: dict[str, Any] = {}
        for key, value in payload.items():
            if isinstance(value, list) and len(value) > 15:
                compact[key] = value[:15]
                compact[f"{key}_truncated_count"] = len(value) - 15
            else:
                compact[key] = value
        return compact
    return text[:max_chars] + f"... [truncated {len(text) - max_chars} chars]"


def compact_history(
    messages: list[dict[str, Any]],
    *,
    max_turns: int = 8,
    max_chars: int = 12000,
) -> list[dict[str, Any]]:
    """Keep the most recent turns verbatim and compact older turns into a single digest note."""
    if len(messages) <= max_turns:
        total = sum(len(str(m.get("content", ""))) for m in messages)
        if total <= max_chars:
            return list(messages)

    split_idx = max(0, len(messages) - max_turns)
    older = messages[:split_idx]
    recent = messages[split_idx:]

    if not older:
        return recent

    digest_lines: list[str] = []
    for msg in older:
        role = str(msg.get("role", "user")).upper()
        content = str(msg.get("content", "")).replace("\n", " ").strip()
        if len(content) > 160:
            content = content[:157] + "..."
        digest_lines.append(f"- {role}: {content}")

    digest = {
        "role": "system",
        "content": (
            f"[Compacted context from {len(older)} earlier turns]\n"
            + "\n".join(digest_lines[-12:])
        ),
    }
    return [digest, *recent]
