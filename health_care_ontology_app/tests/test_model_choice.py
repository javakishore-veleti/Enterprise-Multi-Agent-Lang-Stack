"""Choosing the chat model per question: model list, validation, stored per turn, feedback by model (offline)."""

import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from core.auth import verify_api_key
from routers import v2_feedback, v2_neo4j_patients_search, v2_system_ollama
from services import chat_history_store, feedback_store, ollama_models
from services import patient_agent_common as common
from services import patient_agent_v2 as v2


@pytest.fixture
def app(monkeypatch, tmp_path):
    monkeypatch.setattr(feedback_store, "_path", lambda: tmp_path / "feedback.jsonl")
    monkeypatch.setattr(ollama_models, "chat_models", lambda url: ["qwen2.5:latest", "llama3.2:latest"])
    fake = {}
    monkeypatch.setattr(v2, "ask_patient_agent_v2", lambda pid, q, **kw: fake.setdefault("kw", kw) and {
        "answer": "ok", "question": q, "model": kw.get("model") or "qwen2.5:latest", "input_rejected": False,
        "supported": True, "timings": {"total_seconds": 1.0, "nodes": {}}, "steps": [], "suggestions": [],
        "gate": None, "answer_id": "x",
    })
    application = FastAPI()
    for module in (v2_neo4j_patients_search, v2_feedback, v2_system_ollama):
        application.include_router(module.router)
    application.dependency_overrides[verify_api_key] = lambda: None
    application.state.fake = fake
    return application


def test_chat_models_list_is_offered_with_default(app, monkeypatch):
    monkeypatch.setattr(v2_system_ollama, "get_settings", lambda: {"ollama_local_url": "http://x"})
    body = TestClient(app).get("/v2/system/ollama/chat-models").json()
    assert body["models"] == ["qwen2.5:latest", "llama3.2:latest"]
    assert body["default"] == common.default_model()


def test_unknown_model_is_rejected(app, monkeypatch):
    monkeypatch.setattr(v2_neo4j_patients_search, "__name__", v2_neo4j_patients_search.__name__)
    response = TestClient(app).post(
        "/v2/neo4j/patients/P1/agent-v2-ask", json={"question": "What is recorded?", "model": "evil:latest"}
    )
    assert response.status_code == 422


def test_chosen_model_is_passed_to_the_agent_and_returned(app):
    response = TestClient(app).post(
        "/v2/neo4j/patients/P1/agent-v2-ask", json={"question": "What is recorded?", "model": "llama3.2:latest"}
    )
    assert response.status_code == 200
    assert response.json()["model"] == "llama3.2:latest"
    assert app.state.fake["kw"]["model"] == "llama3.2:latest"


def test_model_is_stored_on_the_agent_message(tmp_path, monkeypatch):
    monkeypatch.setattr(chat_history_store, "root_dir", lambda: tmp_path)
    chat_history_store.append_turn("P1", "What is recorded?", {"answer": "A.", "model": "llama3.2:latest"})
    turn = chat_history_store.list_turns("P1")["turns"][0]
    assert turn["model"] == "llama3.2:latest"


def test_feedback_summary_counts_by_model(tmp_path, monkeypatch):
    monkeypatch.setattr(feedback_store, "_path", lambda: tmp_path / "feedback.jsonl")
    base = {"answer_id": "a", "patient_id": "P1", "question": "Q?", "answer": "A.", "comment": "", "prompt_versions": {}}
    feedback_store.add_feedback({**base, "rating": "up", "model": "qwen2.5:latest"})
    feedback_store.add_feedback({**base, "rating": "down", "model": "llama3.2:latest"})
    feedback_store.add_feedback({**base, "rating": "up", "model": "llama3.2:latest"})
    by_model = feedback_store.summary()["by_model"]
    assert by_model == {"qwen2.5:latest": {"up": 1, "down": 0}, "llama3.2:latest": {"up": 1, "down": 1}}


def test_llm_for_uses_the_named_model(monkeypatch):
    calls = []
    monkeypatch.setattr(common, "_json_call", lambda model, prompt: calls.append(model) or {"ok": True})
    json_fn, _ = common.llm_for("llama3.2:latest")
    assert json_fn("p") == {"ok": True}
    assert calls == ["llama3.2:latest"]
