"""Prometheus metrics and span helpers for the patient agents and LLM calls.

Exposed in Prometheus text format at GET /metrics/prometheus (the JSON counters at
GET /metrics are unchanged). Recording is skipped when OTEL_METRICS_ENABLED is false.
Span attributes are only set when OTEL is on, and never include patient data.

Metrics
- healthcare_agent_steps_total{tool}: patient agent v2 steps, by tool.
- healthcare_agent_checks_total{outcome}: answer check results
  (supported, not_supported, unchecked).
- healthcare_llm_call_seconds{component}: LLM call duration, by component
  (plan, run_cypher, answer, check, planner, response).
- healthcare_llm_tokens_total{component, direction}: tokens from the model
  response, direction input or output. Nothing is recorded when the count is absent.
- healthcare_llm_errors_total{component, error_type}: LLM calls that raised.
- healthcare_guardrail_events_total{guard, result}: guardrail decisions, guard input
  or output, result pass, flag or block.
- healthcare_agent_run_seconds{agent}: whole agent run, agent patient_v2 or multi_agent.
- healthcare_eval_pass_rate{agent}: pass rate of the last eval run (set by
  scripts/eval_patient_agent.py in its own process; the API does not see it).
"""

from __future__ import annotations

import time
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, Iterator

from prometheus_client import CONTENT_TYPE_LATEST, REGISTRY, Counter, Gauge, Histogram, generate_latest

PROMETHEUS_CONTENT_TYPE = CONTENT_TYPE_LATEST

STEPS = Counter("healthcare_agent_steps", "Patient agent v2 steps, by tool.", ["tool"])
CHECKS = Counter("healthcare_agent_checks", "Patient agent v2 answer check outcomes.", ["outcome"])
LLM_SECONDS = Histogram("healthcare_llm_call_seconds", "LLM call duration, by component.", ["component"])
LLM_TOKENS = Counter("healthcare_llm_tokens", "Tokens reported by the model, by component and direction.", ["component", "direction"])
LLM_ERRORS = Counter("healthcare_llm_errors", "LLM calls that raised, by component and error type.", ["component", "error_type"])
GUARDRAILS = Counter("healthcare_guardrail_events", "Guardrail decisions, by guard and result.", ["guard", "result"])
AGENT_RUN_SECONDS = Histogram("healthcare_agent_run_seconds", "Whole agent run duration, by agent.", ["agent"])
EVAL_PASS_RATE = Gauge("healthcare_eval_pass_rate", "Pass rate of the last eval run, by agent.", ["agent"])

_component: ContextVar[str | None] = ContextVar("llm_component", default=None)


def _enabled() -> bool:
    from core.config import get_settings

    return bool(get_settings().get("otel_metrics_enabled", True))


def set_span_attr(key: str, value: Any) -> None:
    """Set an attribute on the current span when OTEL is recording. Never raises."""
    _set_span_attr(key, value)


def _set_span_attr(key: str, value: Any) -> None:
    try:
        from opentelemetry import trace

        span = trace.get_current_span()
        if span is not None and span.is_recording():
            span.set_attribute(key, value)
    except Exception:
        pass


@contextmanager
def llm_timer(component: str) -> Iterator[None]:
    """Time the wrapped LLM call, and mark the component so token counts and errors are attributed to it."""
    start = time.perf_counter()
    token = _component.set(component)
    try:
        yield
    except Exception as exc:
        if _enabled():
            LLM_ERRORS.labels(component=component, error_type=type(exc).__name__).inc()
        raise
    finally:
        _component.reset(token)
        if _enabled():
            LLM_SECONDS.labels(component=component).observe(time.perf_counter() - start)


def record_usage(message: Any, component: str | None = None) -> None:
    """Record input and output tokens from a model response.

    Reads usage_metadata (input_tokens, output_tokens) when present, else the Ollama
    response_metadata (prompt_eval_count, eval_count). A missing count is not recorded.
    """
    usage = getattr(message, "usage_metadata", None) or {}
    prompt = usage.get("input_tokens")
    completion = usage.get("output_tokens")
    if prompt is None and completion is None:
        meta = getattr(message, "response_metadata", None) or {}
        prompt = meta.get("prompt_eval_count")
        completion = meta.get("eval_count")
    if prompt is None and completion is None:
        return
    comp = component or _component.get() or "unknown"
    if prompt is not None:
        _set_span_attr("llm.token_count.prompt", int(prompt))
    if completion is not None:
        _set_span_attr("llm.token_count.completion", int(completion))
    if _enabled():
        if prompt is not None:
            LLM_TOKENS.labels(component=comp, direction="input").inc(int(prompt))
        if completion is not None:
            LLM_TOKENS.labels(component=comp, direction="output").inc(int(completion))


def record_step(tool: str) -> None:
    if _enabled():
        STEPS.labels(tool=tool).inc()


def record_check(outcome: str) -> None:
    if _enabled():
        CHECKS.labels(outcome=outcome).inc()


def record_guardrail(guard: str, result: str) -> None:
    """guard is input or output; result is pass, flag or block."""
    _set_span_attr("guardrail.result", result)
    if _enabled():
        GUARDRAILS.labels(guard=guard, result=result).inc()


@contextmanager
def agent_run_timer(agent: str) -> Iterator[None]:
    start = time.perf_counter()
    try:
        yield
    finally:
        if _enabled():
            AGENT_RUN_SECONDS.labels(agent=agent).observe(time.perf_counter() - start)


def set_eval_pass_rate(agent: str, rate: float) -> None:
    if _enabled():
        EVAL_PASS_RATE.labels(agent=agent).set(rate)


def refresh_eval_gauges() -> None:
    """Set healthcare_eval_pass_rate from the stored latest eval results (eval_results.json)."""
    from services import eval_store

    try:
        results = eval_store.latest()
    except Exception:
        return
    for agent, result in results.items():
        rate = result.get("pass_rate")
        if rate is not None:
            EVAL_PASS_RATE.labels(agent=agent).set(float(rate))


def prometheus_text() -> bytes:
    refresh_eval_gauges()
    return generate_latest(REGISTRY)
