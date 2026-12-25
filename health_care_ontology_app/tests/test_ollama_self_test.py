"""Ollama install self-test: pull if missing, prove it answers, remove if the test pulled it (offline)."""

import time

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from core.auth import verify_api_key
from routers import v2_system_ollama
from services import ollama_install

SETTINGS = {
    "ollama_deployment": "local",
    "ollama_local_url": "http://fake-local:11434",
    "ollama_node_urls": [],
    "ollama_server_url": "",
    "ollama_test_model": "qwen2.5:0.5b",
    "ollama_model": "llama3.2:latest",
}


class FakeClient:
    def __init__(self, installed, reply="OK", fail_pull=False):
        self.installed = list(installed)
        self.reply = reply
        self.fail_pull = fail_pull
        self.calls = []

    def list(self):
        return {"models": [{"model": m} for m in self.installed]}

    def pull(self, model, stream=False):
        self.calls.append(("pull", model))
        if self.fail_pull:
            raise ConnectionError("pull refused")
        self.installed.append(model)
        return iter([{"status": "pulling manifest"}, {"status": "success"}])

    def generate(self, model, prompt, options=None):
        self.calls.append(("generate", model))
        return {"response": self.reply}

    def delete(self, model):
        self.calls.append(("delete", model))
        self.installed.remove(model)


@pytest.fixture(autouse=True)
def reset_factory():
    yield
    ollama_install.set_client_factory(None)


def wait_done(job_id):
    for _ in range(200):
        job = ollama_install.get_job(job_id)
        if job["status"] in ("completed", "failed"):
            return job
        time.sleep(0.01)
    raise AssertionError("self-test did not finish")


def test_missing_model_is_pulled_answers_and_is_removed():
    client = FakeClient(installed=["llama3.2:latest"])
    ollama_install.set_client_factory(lambda url: client)
    job = wait_done(ollama_install.start_self_test(SETTINGS)["job_id"])
    assert job["status"] == "completed"
    assert job["targets"][0]["generated"] == "OK"
    assert [c[0] for c in client.calls] == ["pull", "generate", "delete"]
    assert "qwen2.5:0.5b" not in client.installed


def test_installed_model_is_not_pulled_or_removed():
    client = FakeClient(installed=["qwen2.5:0.5b"])
    ollama_install.set_client_factory(lambda url: client)
    job = wait_done(ollama_install.start_self_test(SETTINGS)["job_id"])
    assert job["status"] == "completed"
    assert [c[0] for c in client.calls] == ["generate"]
    assert "qwen2.5:0.5b" in client.installed


def test_empty_reply_fails_and_keeps_the_pulled_model_for_inspection():
    client = FakeClient(installed=[], reply="   ")
    ollama_install.set_client_factory(lambda url: client)
    job = wait_done(ollama_install.start_self_test(SETTINGS)["job_id"])
    assert job["status"] == "failed"
    assert "empty reply" in job["targets"][0]["error"]
    assert ("delete", "qwen2.5:0.5b") not in client.calls


def test_pull_failure_is_recorded_not_raised():
    client = FakeClient(installed=[], fail_pull=True)
    ollama_install.set_client_factory(lambda url: client)
    job = wait_done(ollama_install.start_self_test(SETTINGS)["job_id"])
    assert job["status"] == "failed"
    assert "pull refused" in job["targets"][0]["error"]


def test_unreachable_target_fails_cleanly():
    class Down:
        def list(self):
            raise ConnectionError("no route")
    ollama_install.set_client_factory(lambda url: Down())
    job = wait_done(ollama_install.start_self_test(SETTINGS)["job_id"])
    assert job["status"] == "failed"
    assert "no route" in job["targets"][0]["error"]


def test_route_returns_202_and_job_is_readable(monkeypatch):
    client = FakeClient(installed=["qwen2.5:0.5b"])
    ollama_install.set_client_factory(lambda url: client)
    monkeypatch.setattr(v2_system_ollama, "get_settings", lambda: SETTINGS)
    app = FastAPI()
    app.dependency_overrides[verify_api_key] = lambda: None
    app.include_router(v2_system_ollama.router)
    c = TestClient(app)
    r = c.post("/v2/system/ollama/self-test")
    assert r.status_code == 202
    job_id = r.json()["job_id"]
    wait_done(job_id)
    assert c.get(f"/v2/system/ollama/jobs/{job_id}").json()["status"] == "completed"
