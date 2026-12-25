"""Feedback capture, dataset export, eval results, prompt versions, and the multi-agent timer.

Offline: the stores write to a temp folder, and auth is overridden for the test client.
"""

import re

import pytest
from fastapi.testclient import TestClient

import api
from core import metrics_llm
from core.auth import verify_api_key
from services import eval_store, feedback_store, patient_agent_v2


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(feedback_store, "RUNTIME_DIR", tmp_path)
    monkeypatch.setattr(eval_store, "RUNTIME_DIR", tmp_path)
    api.app.dependency_overrides[verify_api_key] = lambda: None
    try:
        yield TestClient(api.app)
    finally:
        api.app.dependency_overrides.pop(verify_api_key, None)


def _feedback(rating="up", **extra):
    body = {
        "patient_id": "P1",
        "question": "Does this patient have hypertension?",
        "answer": "No hypertension is recorded.",
        "answer_id": "abc123",
        "rating": rating,
        "prompt_versions": {"plan": "1111111111", "cypher": "2222222222", "answer": "3333333333", "check": "4444444444"},
    }
    body.update(extra)
    return body


def test_prompt_versions_are_short_hashes_per_prompt():
    versions = patient_agent_v2.prompt_versions()
    assert set(versions) == {"gate", "plan", "cypher", "answer", "check"}
    for value in versions.values():
        assert re.fullmatch(r"[0-9a-f]{10}", value)
    assert versions == patient_agent_v2.PROMPT_VERSIONS


def test_feedback_post_returns_id_and_is_listed(client):
    r = client.post("/v2/feedback", json=_feedback("up"))
    assert r.status_code == 201
    assert r.json()["id"]
    summary = client.get("/v2/feedback/summary").json()
    assert summary["total"] == 1
    assert summary["up"] == 1 and summary["down"] == 0
    key = "1111111111|2222222222|3333333333|4444444444"
    assert summary["by_prompt_version"][key] == {"up": 1, "down": 0}


def test_feedback_rejects_bad_rating(client):
    assert client.post("/v2/feedback", json=_feedback("meh")).status_code == 422


def test_feedback_rejects_long_comment(client):
    assert client.post("/v2/feedback", json=_feedback("down", comment="x" * 1001)).status_code == 422


def test_feedback_export_filters_by_rating_and_marks_unreviewed(client):
    client.post("/v2/feedback", json=_feedback("up"))
    client.post("/v2/feedback", json=_feedback("down", comment="wrong count"))
    down = client.get("/v2/feedback/export", params={"rating": "down"}).json()["cases"]
    assert len(down) == 1
    assert down[0]["reviewed"] is False
    assert down[0]["comment"] == "wrong count"
    assert len(client.get("/v2/feedback/export").json()["cases"]) == 2
    assert client.get("/v2/feedback/export", params={"rating": "maybe"}).status_code == 422


def test_eval_results_post_get_and_validation(client):
    r = client.post("/v2/eval/results", json={"agent": "patient_v2", "total": 7, "passed": 5})
    assert r.status_code == 201
    assert r.json()["pass_rate"] == pytest.approx(5 / 7)
    latest = client.get("/v2/eval/results").json()
    assert latest["patient_v2"]["passed"] == 5
    assert client.post("/v2/eval/results", json={"agent": "other", "total": 1, "passed": 1}).status_code == 422
    assert client.post("/v2/eval/results", json={"agent": "patient_v2", "total": 2, "passed": 3}).status_code == 422


def test_metrics_scrape_sets_eval_pass_rate_gauge(client):
    client.post("/v2/eval/results", json={"agent": "patient_v2", "total": 4, "passed": 3})
    text = client.get("/metrics/prometheus").text
    assert 'healthcare_eval_pass_rate{agent="patient_v2"} 0.75' in text


def test_ask_v2_returns_answer_id_and_prompt_versions(monkeypatch):
    class FakeGraph:
        def invoke(self, state):
            return {"answer": "ok", "observations": [], "steps": 0, "trace": [], "supported": True}

    monkeypatch.setattr(patient_agent_v2, "build_patient_agent_v2", lambda **kwargs: FakeGraph())
    out = patient_agent_v2.ask_patient_agent_v2(
        "P1", "q", schema={}, generate_json=lambda p: {}, answer_text=lambda p: "", run_query=lambda c, p: []
    )
    assert re.fullmatch(r"[0-9a-f]{32}", out["answer_id"])
    assert out["prompt_versions"] == patient_agent_v2.PROMPT_VERSIONS


def test_multi_agent_run_timer_records_histogram():
    before = metrics_llm.AGENT_RUN_SECONDS.labels(agent="multi_agent")._sum.get()
    with metrics_llm.agent_run_timer("multi_agent"):
        pass
    after = metrics_llm.AGENT_RUN_SECONDS.labels(agent="multi_agent")._sum.get()
    assert after >= before
