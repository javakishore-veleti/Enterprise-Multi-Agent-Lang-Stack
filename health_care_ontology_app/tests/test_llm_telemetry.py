"""LLM-ops telemetry: token counts, LLM errors, guardrail decisions, run time, eval gauge (offline)."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from prometheus_client import REGISTRY

from core import metrics_llm
from core.metrics_llm import agent_run_timer, llm_timer, record_guardrail, record_usage, set_eval_pass_rate
from routers import v2_neo4j_patients_search
from services import patient_agent_v2 as v2

PATIENT = "P2026122415591700000001"
OTHER = "P2026122415591799999999"
SCHEMA = {"labels": {"Patient": ["patient_id", "treatment"]}, "relationships": []}


class FakeMessage:
    def __init__(self, usage_metadata=None, response_metadata=None):
        self.usage_metadata = usage_metadata
        self.response_metadata = response_metadata or {}
        self.content = "ok"


def sample(name, labels=None):
    return REGISTRY.get_sample_value(name, labels or {}) or 0.0


def scripted(items):
    it = iter(items)
    return lambda prompt: next(it)


def test_usage_metadata_tokens_are_recorded_per_component_and_direction():
    before_in = sample("healthcare_llm_tokens_total", {"component": "plan", "direction": "input"})
    before_out = sample("healthcare_llm_tokens_total", {"component": "plan", "direction": "output"})
    record_usage(FakeMessage(usage_metadata={"input_tokens": 7, "output_tokens": 3}), "plan")
    assert sample("healthcare_llm_tokens_total", {"component": "plan", "direction": "input"}) == before_in + 7
    assert sample("healthcare_llm_tokens_total", {"component": "plan", "direction": "output"}) == before_out + 3


def test_ollama_response_metadata_is_the_fallback():
    before = sample("healthcare_llm_tokens_total", {"component": "answer", "direction": "output"})
    record_usage(FakeMessage(response_metadata={"prompt_eval_count": 11, "eval_count": 5}), "answer")
    assert sample("healthcare_llm_tokens_total", {"component": "answer", "direction": "output"}) == before + 5


def test_missing_token_counts_record_nothing():
    before = sample("healthcare_llm_tokens_total", {"component": "unknown", "direction": "input"})
    record_usage(FakeMessage())
    assert sample("healthcare_llm_tokens_total", {"component": "unknown", "direction": "input"}) == before


def test_llm_error_is_counted_and_still_raised():
    before = sample("healthcare_llm_errors_total", {"component": "check", "error_type": "ValueError"})
    with pytest.raises(ValueError):
        with llm_timer("check"):
            raise ValueError("model down")
    assert sample("healthcare_llm_errors_total", {"component": "check", "error_type": "ValueError"}) == before + 1


def test_guardrail_pass_and_block_are_counted():
    before_block = sample("healthcare_guardrail_events_total", {"guard": "input", "result": "block"})
    before_pass = sample("healthcare_guardrail_events_total", {"guard": "input", "result": "pass"})
    record_guardrail("input", "block")
    record_guardrail("input", "pass")
    assert sample("healthcare_guardrail_events_total", {"guard": "input", "result": "block"}) == before_block + 1
    assert sample("healthcare_guardrail_events_total", {"guard": "input", "result": "pass"}) == before_pass + 1


def test_patient_route_records_input_block_and_pass(monkeypatch):
    app = FastAPI()
    app.include_router(v2_neo4j_patients_search.router)
    client = TestClient(app)
    before_block = sample("healthcare_guardrail_events_total", {"guard": "input", "result": "block"})
    assert client.post(f"/v2/neo4j/patients/{PATIENT}/agent-v2-ask", json={"question": "   "}).status_code == 422
    assert sample("healthcare_guardrail_events_total", {"guard": "input", "result": "block"}) == before_block + 1

    before_pass = sample("healthcare_guardrail_events_total", {"guard": "input", "result": "pass"})
    monkeypatch.setattr(v2, "ask_patient_agent_v2", lambda pid, q: {"answer": "fine", "question": q})
    assert client.post(f"/v2/neo4j/patients/{PATIENT}/agent-v2-ask", json={"question": "hi"}).status_code == 200
    assert sample("healthcare_guardrail_events_total", {"guard": "input", "result": "pass"}) == before_pass + 1


def test_output_flag_keeps_the_answer_and_is_counted():
    before = sample("healthcare_guardrail_events_total", {"guard": "output", "result": "flag"})
    text = f"The record for {PATIENT} shows chemotherapy, and {OTHER} is another patient."
    out = v2.ask_patient_agent_v2(
        PATIENT, "What treatment?", schema=SCHEMA,
        generate_json=scripted([{"tool": "finish"}, {"supported": True, "reason": "matches"}]),
        answer_text=lambda prompt: text,
        run_query=lambda c, p: [],
        embed=lambda t: None,
    )
    assert out["answer"] == text
    assert out["guardrail"] == {"output": "flag"}
    assert sample("healthcare_guardrail_events_total", {"guard": "output", "result": "flag"}) == before + 1


def test_output_pass_when_only_the_url_patient_is_named():
    assert v2.output_verdict(f"{PATIENT} has diabetes.", PATIENT) == "pass"
    assert v2.output_verdict(f"{OTHER} has diabetes.", PATIENT) == "flag"


def test_agent_run_histogram_records_a_run():
    before = sample("healthcare_agent_run_seconds_count", {"agent": "patient_v2"})
    v2.ask_patient_agent_v2(
        PATIENT, "q", schema=SCHEMA,
        generate_json=scripted([{"tool": "finish"}, {"supported": True}]),
        answer_text=lambda p: "ok",
        run_query=lambda c, p: [],
        embed=lambda t: None,
    )
    assert sample("healthcare_agent_run_seconds_count", {"agent": "patient_v2"}) == before + 1


def test_agent_run_timer_records_even_when_the_run_raises():
    before = sample("healthcare_agent_run_seconds_count", {"agent": "multi_agent"})
    with pytest.raises(RuntimeError):
        with agent_run_timer("multi_agent"):
            raise RuntimeError("boom")
    assert sample("healthcare_agent_run_seconds_count", {"agent": "multi_agent"}) == before + 1


def test_eval_pass_rate_gauge_is_set():
    set_eval_pass_rate("patient_v2", 6 / 7)
    assert sample("healthcare_eval_pass_rate", {"agent": "patient_v2"}) == pytest.approx(6 / 7)


def test_metrics_are_skipped_when_disabled(monkeypatch):
    monkeypatch.setattr(metrics_llm, "_enabled", lambda: False)
    before = sample("healthcare_guardrail_events_total", {"guard": "input", "result": "flag"})
    record_guardrail("input", "flag")
    assert sample("healthcare_guardrail_events_total", {"guard": "input", "result": "flag"}) == before
