"""Prometheus metrics for the patient agents and LLM calls.

Exposed in Prometheus text format at GET /metrics/prometheus (the JSON counters at
GET /metrics are unchanged). Recording is skipped when OTEL_METRICS_ENABLED is false.

Metrics
- healthcare_agent_steps_total{tool}: patient agent v2 steps, by tool.
- healthcare_llm_call_seconds{component}: LLM call duration, by component
  (plan, run_cypher, answer, check, planner, response).
- healthcare_agent_checks_total{outcome}: answer check results
  (supported, not_supported, unchecked).
"""

from __future__ import annotations

import time
from contextlib import contextmanager
from typing import Iterator

from prometheus_client import CONTENT_TYPE_LATEST, REGISTRY, Counter, Histogram, generate_latest

PROMETHEUS_CONTENT_TYPE = CONTENT_TYPE_LATEST

STEPS = Counter("healthcare_agent_steps", "Patient agent v2 steps, by tool.", ["tool"])
LLM_SECONDS = Histogram("healthcare_llm_call_seconds", "LLM call duration, by component.", ["component"])
CHECKS = Counter("healthcare_agent_checks", "Patient agent v2 answer check outcomes.", ["outcome"])


def _enabled() -> bool:
    from core.config import get_settings

    return bool(get_settings().get("otel_metrics_enabled", True))


@contextmanager
def llm_timer(component: str) -> Iterator[None]:
    """Record how long the wrapped LLM call takes."""
    start = time.perf_counter()
    try:
        yield
    finally:
        if _enabled():
            LLM_SECONDS.labels(component=component).observe(time.perf_counter() - start)


def record_step(tool: str) -> None:
    if _enabled():
        STEPS.labels(tool=tool).inc()


def record_check(outcome: str) -> None:
    if _enabled():
        CHECKS.labels(outcome=outcome).inc()


def prometheus_text() -> bytes:
    return generate_latest(REGISTRY)
