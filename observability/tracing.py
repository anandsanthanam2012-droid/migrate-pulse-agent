"""Structured JSON logging, trace_id propagation, token logging, and active PII scrubbing."""

from __future__ import annotations

import contextvars
import functools
import json
import logging
import time
import uuid
from collections.abc import Callable
from typing import Any

from observability.pii import scrub_pii

logger = logging.getLogger("migrate_pulse")
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)

_trace_id_var: contextvars.ContextVar[str] = contextvars.ContextVar("trace_id", default="")
_agent_timers: dict[tuple[str, str], float] = {}


def get_trace_id() -> str:
    """Return active trace_id or generate a new one for the current execution context."""
    tid = _trace_id_var.get()
    if not tid:
        tid = uuid.uuid4().hex[:16]
        _trace_id_var.set(tid)
    return tid


def set_trace_id(trace_id: str) -> None:
    _trace_id_var.set(trace_id)


def _summarize_kwargs(kwargs: dict[str, Any]) -> dict[str, str]:
    """Redact raw argument values and log types/lengths only for safer tracing."""
    summary: dict[str, str] = {}
    for key, val in kwargs.items():
        if val is None:
            summary[key] = "None"
        elif isinstance(val, str):
            summary[key] = f"str(len={len(val)})"
        else:
            summary[key] = type(val).__name__
    return summary


def emit_event(event_type: str, **fields: Any) -> dict[str, Any]:
    """Emit a PII-scrubbed structured JSON log event for Cloud Logging or local inspection."""
    payload = {
        "event_type": event_type,
        "trace_id": get_trace_id(),
        "timestamp_ms": int(time.time() * 1000),
        **scrub_pii(fields),
    }
    logger.info(json.dumps(payload, default=str))
    return payload


def trace_tool(tool_name: str) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Decorator that logs tool invocation latency, status, and PII-scrubbed errors."""

    def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
        @functools.wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            span_id = uuid.uuid4().hex[:12]
            start = time.perf_counter()
            emit_event(
                "tool_start",
                span_id=span_id,
                tool=tool_name,
                arg_summary=_summarize_kwargs(kwargs),
            )
            try:
                result = func(*args, **kwargs)
                duration_ms = round((time.perf_counter() - start) * 1000, 2)
                if isinstance(result, dict):
                    status = result.get("status", "ok")
                elif hasattr(result, "status"):
                    status = str(result.status)
                else:
                    status = "ok"
                emit_event(
                    "tool_end",
                    span_id=span_id,
                    tool=tool_name,
                    status=status,
                    duration_ms=duration_ms,
                )
                return result
            except Exception as exc:
                duration_ms = round((time.perf_counter() - start) * 1000, 2)
                emit_event(
                    "tool_error",
                    span_id=span_id,
                    tool=tool_name,
                    duration_ms=duration_ms,
                    error=str(exc),
                )
                return {"status": "error", "error": str(scrub_pii(str(exc)))}

        return wrapper

    return decorator


def before_agent_callback(callback_context: Any) -> None:
    """ADK callback executed before an agent begins handling a turn."""
    agent_name = getattr(callback_context, "agent_name", "unknown_agent")
    tid = uuid.uuid4().hex[:16]
    set_trace_id(tid)
    _agent_timers[(agent_name, tid)] = time.perf_counter()
    emit_event("agent_start", agent=agent_name)


def after_agent_callback(callback_context: Any) -> None:
    """ADK callback executed after an agent finishes handling a turn."""
    agent_name = getattr(callback_context, "agent_name", "unknown_agent")
    tid = get_trace_id()
    start = _agent_timers.pop((agent_name, tid), None)
    duration_ms = round((time.perf_counter() - start) * 1000, 2) if start else None
    emit_event("agent_end", agent=agent_name, duration_ms=duration_ms)


def after_model_callback(callback_context: Any, llm_response: Any) -> None:
    """ADK callback recording LLM response completion and token usage metadata."""
    agent_name = getattr(callback_context, "agent_name", "unknown_agent")
    usage = getattr(llm_response, "usage_metadata", None)
    emit_event(
        "model_response",
        agent=agent_name,
        prompt_tokens=getattr(usage, "prompt_token_count", None) if usage else None,
        candidate_tokens=getattr(usage, "candidates_token_count", None) if usage else None,
        total_tokens=getattr(usage, "total_token_count", None) if usage else None,
    )
