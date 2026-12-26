"""Observability for the patient agents: span helpers, metrics, and the Prometheus route (offline)."""

from fastapi import FastAPI
from fastapi.testclient import TestClient
from prometheus_client import REGISTRY

from enterprise import observability
from routers import system
from services import patient_agent_v2 as v2

SCHEMA = {"labels": {"Patient": ["patient_id", "treatment"], "Diagnosis": ["code", "name"]}, "relationships": ["HAS_DIAGNOSIS"]}


def fake_generate(prompt: str) -> dict:
    if "Check the answer" in prompt:
        return {"supported": True, "reason": "matches the record"}
    return {"tool": "finish", "args": {}}


def run_v2(question="What treatment was recorded?"):
    return v2.ask_patient_agent_v2(
        "P1", question, schema=SCHEMA,
        generate_json=fake_generate,
        answer_text=lambda prompt: "Chemotherapy was recorded.",
        run_query=lambda cypher, params: [{"treatment": "Chemotherapy"}],
        embed=lambda text: None,
    )


def sample(name: str, labels: dict) -> float:
    value = REGISTRY.get_sample_value(name, labels)
    return 0.0 if value is None else value


def test_span_helper_is_a_no_op_when_otel_is_off(monkeypatch):
    monkeypatch.setattr(observability, "_otel_tracer", None)
    with observability.trace_span("agent.v2.act", {"agent.tool": "patient_facts"}) as sp:
        assert sp is None


def test_traced_decorator_returns_the_function_result_when_otel_is_off(monkeypatch):
    monkeypatch.setattr(observability, "_otel_tracer", None)

    @observability.traced("agent.test")
    def add(a, b):
        return a + b

    assert add(2, 3) == 5
    assert add.__name__ == "add"


def test_v2_result_is_the_same_with_otel_off(monkeypatch):
    monkeypatch.setattr(observability, "_otel_tracer", None)
    out = run_v2()
    assert out["answer"] == "Chemotherapy was recorded."
    assert out["supported"] is True
    assert [s["tool"] for s in out["steps"]] == ["patient_facts"]
    assert out["rows"] == [{"treatment": "Chemotherapy"}]


def test_metrics_count_steps_checks_and_llm_calls(monkeypatch):
    monkeypatch.setattr(observability, "_otel_tracer", None)
    before_step = sample("healthcare_agent_steps_total", {"tool": "patient_facts"})
    before_check = sample("healthcare_agent_checks_total", {"outcome": "supported"})
    before_answer = sample("healthcare_llm_call_seconds_count", {"component": "answer"})
    before_plan = sample("healthcare_llm_call_seconds_count", {"component": "plan"})

    run_v2()

    assert sample("healthcare_agent_steps_total", {"tool": "patient_facts"}) == before_step + 1
    assert sample("healthcare_agent_checks_total", {"outcome": "supported"}) == before_check + 1
    assert sample("healthcare_llm_call_seconds_count", {"component": "answer"}) == before_answer + 1
    # The stored record already returned rows, so the planner model is not called.
    assert sample("healthcare_llm_call_seconds_count", {"component": "plan"}) == before_plan


def test_metrics_are_not_recorded_when_disabled(monkeypatch):
    from core import metrics_llm
    monkeypatch.setattr(metrics_llm, "_enabled", lambda: False)
    before = sample("healthcare_agent_checks_total", {"outcome": "not_supported"})

    def generate_bad(prompt):
        if "Check the answer" in prompt:
            return {"supported": False, "reason": "no"}
        return {"tool": "finish", "args": {}}

    v2.ask_patient_agent_v2(
        "P1", "q", schema=SCHEMA, generate_json=generate_bad,
        answer_text=lambda p: "x", run_query=lambda c, p: [], embed=lambda t: None,
    )
    assert sample("healthcare_agent_checks_total", {"outcome": "not_supported"}) == before


def test_prometheus_route_serves_text_and_the_json_route_is_unchanged(monkeypatch):
    monkeypatch.setattr(observability, "_otel_tracer", None)
    run_v2()
    app = FastAPI()
    app.include_router(system.router)
    client = TestClient(app)

    prom = client.get("/metrics/prometheus")
    assert prom.status_code == 200
    assert prom.headers["content-type"].startswith("text/plain")
    assert "healthcare_agent_steps_total" in prom.text
    assert "healthcare_llm_call_seconds" in prom.text

    as_json = client.get("/metrics")
    assert as_json.status_code == 200
    assert set(as_json.json().keys()) == {"started_at", "counters"}


def test_v2_emits_spans_with_tool_and_row_attributes(monkeypatch):
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    monkeypatch.setattr(observability, "_otel_tracer", provider.get_tracer("test"))

    run_v2()

    spans = {s.name: s for s in exporter.get_finished_spans()}
    assert {"agent.v2.plan", "agent.v2.act", "agent.v2.answer", "agent.v2.check"} <= set(spans)
    act = spans["agent.v2.act"]
    assert act.attributes["agent.tool"] == "patient_facts"
    assert act.attributes["agent.rows"] == 1
    assert spans["agent.v2.check"].attributes["agent.supported"] is True
    # No patient data or question text is recorded on any span.
    for s in spans.values():
        assert "What treatment" not in str(dict(s.attributes))
        assert "P1" not in str(dict(s.attributes))
