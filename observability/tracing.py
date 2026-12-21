"""Structured JSON logging and tracing decorator for MigratePulse tools."""

from __future__ import annotations

import functools
import json
import logging
import time
import uuid
from typing import Any, Callable

logger = logging.getLogger("migrate_pulse")
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)


def emit_event(event_type: str, **fields: Any) -> None:
    """Emit a structured JSON log event suitable for Cloud Logging or local inspection."""
    payload = {
        "event_type": event_type,
        "timestamp_ms": int(time.time() * 1000),
        **fields,
    }
    logger.info(json.dumps(payload, default=str))


def trace_tool(tool_name: str) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Decorator that logs tool invocation latency, status, and errors."""

    def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
        @functools.wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            span_id = uuid.uuid4().hex[:12]
            start = time.perf_counter()
            emit_event("tool_start", span_id=span_id, tool=tool_name, kwargs=kwargs)
            try:
                result = func(*args, **kwargs)
                duration_ms = round((time.perf_counter() - start) * 1000, 2)
                status = "error" if isinstance(result, dict) and result.get("status") == "error" else "ok"
                emit_event(
                    "tool_end",
                    span_id=span_id,
                    tool=tool_name,
                    status=status,
                    duration_ms=duration_ms,
                )
                return result
            except Exception as exc:  # pragma: no cover - defensive logging
                duration_ms = round((time.perf_counter() - start) * 1000, 2)
                emit_event(
                    "tool_error",
                    span_id=span_id,
                    tool=tool_name,
                    duration_ms=duration_ms,
                    error=str(exc),
                )
                return {"status": "error", "error": str(exc)}

        return wrapper

    return decorator
