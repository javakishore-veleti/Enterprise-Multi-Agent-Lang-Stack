"""Ollama model check and install: offline, with a fake client (no network, nothing pulled)."""

import threading
import time

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from routers import v2_system_ollama
from services import ollama_install

CHAT = "qwen2.5:latest"
EMBED = "nomic-embed-text:latest"


def settings(**over):
    base = {
        "ollama_deployment": "local",
        "ollama_local_url": "http://local:11434",
        "ollama_node_urls": [],
        "ollama_server_url": "",
        "ollama_model": CHAT,
        "embedding_model": EMBED,
    }
    base.update(over)
    return base


class FakeClient:
    def __init__(self, host, models=(), down=False, pull_fn=None):
        self.host, self.models, self.down, self.pull_fn = host, list(models), down, pull_fn

    def list(self):
        if self.down:
            raise ConnectionError("connection refused")
        return {"models": [{"model": m} for m in self.models]}

    def pull(self, model, stream=False):
        if self.pull_fn:
            return self.pull_fn(self.host, model)
        return iter([{"status": "pulling manifest"}, {"status": "success"}])


@pytest.fixture(autouse=True)
def reset_jobs():
    ollama_install._jobs.clear()
    yield
    ollama_install._jobs.clear()
    ollama_install.set_client_factory(None)


def use(factory):
    ollama_install.set_client_factory(factory)


def wait_done(job_id, timeout=5.0):
    end = time.time() + timeout
    while time.time() < end:
        job = ollama_install.get_job(job_id)
        if job["status"] in ("completed", "failed"):
            return job
        time.sleep(0.01)
    raise AssertionError("install did not finish")


# ---- status

def test_local_status_with_both_models():
    use(lambda host: FakeClient(host, models=[CHAT, EMBED]))
    s = ollama_install.check_status(settings())
    assert s["deployment"] == "local"
    assert s["all_ready"] is True
    node = s["nodes"][0]
    assert node["reachable"] and node["chat_model_present"] and node["embedding_model_present"]


def test_local_status_without_chat_model_is_not_ready():
    use(lambda host: FakeClient(host, models=[EMBED]))
    s = ollama_install.check_status(settings())
    assert s["all_ready"] is False
    assert s["nodes"][0]["chat_model_present"] is False
    assert s["nodes"][0]["embedding_model_present"] is True


def test_tag_suffix_is_matched_both_ways():
    use(lambda host: FakeClient(host, models=["qwen2.5:latest", "nomic-embed-text"]))
    s = ollama_install.check_status(settings(ollama_model="qwen2.5"))
    assert s["nodes"][0]["chat_model_present"] is True


def test_each_node_reports_one_unreachable():
    def factory(host):
        return FakeClient(host, models=[CHAT, EMBED], down=(host == "http://node2:11434"))

    use(factory)
    s = ollama_install.check_status(settings(
        ollama_deployment="each_node", ollama_node_urls=["http://node1:11434", "http://node2:11434"]))
    assert s["deployment"] == "each_node"
    assert [n["reachable"] for n in s["nodes"]] == [True, False]
    assert "ConnectionError" in s["nodes"][1]["error"]
    assert s["all_ready"] is False


def test_dedicated_server_without_url_is_an_error_not_a_guess():
    s = ollama_install.check_status(settings(ollama_deployment="dedicated_server", ollama_server_url=""))
    assert s["nodes"] == []
    assert "OLLAMA_SERVER_URL is empty" in s["note"]
    assert s["all_ready"] is False


def test_dedicated_server_uses_its_url():
    use(lambda host: FakeClient(host, models=[CHAT, EMBED]))
    s = ollama_install.check_status(settings(ollama_deployment="dedicated_server", ollama_server_url="http://gpu:11434"))
    assert s["nodes"][0]["url"] == "http://gpu:11434"


def test_unknown_deployment_falls_back_to_local_and_says_so():
    use(lambda host: FakeClient(host, models=[CHAT, EMBED]))
    s = ollama_install.check_status(settings(ollama_deployment="mainframe"))
    assert s["deployment"] == "local"
    assert s["nodes"][0]["url"] == "http://local:11434"
    assert "Unknown OLLAMA_DEPLOYMENT 'mainframe'" in s["note"]


# ---- install

def test_install_completes_and_records_progress():
    use(lambda host: FakeClient(host))
    job = ollama_install.start_install(CHAT, settings())
    assert job["status"] in ("running", "completed")  # the fake pull can finish first
    done = wait_done(job["job_id"])
    assert done["status"] == "completed"
    assert done["targets"][0]["status"] == "completed"
    assert "success" in done["targets"][0]["progress"]


def test_second_install_of_same_model_returns_running_job():
    gate = threading.Event()

    def slow_pull(host, model):
        gate.wait(5)
        return iter([{"status": "success"}])

    use(lambda host: FakeClient(host, pull_fn=slow_pull))
    first = ollama_install.start_install(CHAT, settings())
    second = ollama_install.start_install(CHAT, settings())
    assert second["job_id"] == first["job_id"]
    gate.set()
    wait_done(first["job_id"])
    assert len(ollama_install._jobs) == 1


def test_install_failure_is_recorded_in_the_job():
    def broken(host, model):
        raise RuntimeError("disk full")

    use(lambda host: FakeClient(host, pull_fn=broken))
    job = ollama_install.start_install(CHAT, settings())
    done = wait_done(job["job_id"])
    assert done["status"] == "failed"
    assert done["targets"][0]["status"] == "failed"
    assert "RuntimeError: disk full" in done["targets"][0]["error"]


def test_install_with_no_target_fails_without_a_thread():
    job = ollama_install.start_install(CHAT, settings(ollama_deployment="dedicated_server", ollama_server_url=""))
    assert job["status"] == "failed"
    assert "OLLAMA_SERVER_URL is empty" in job["error"]


# ---- routes

def make_client(monkeypatch, cfg=None):
    app = FastAPI()
    app.include_router(v2_system_ollama.router)
    monkeypatch.setattr(v2_system_ollama, "get_settings", lambda: cfg or settings())
    return TestClient(app)


def test_status_route(monkeypatch):
    use(lambda host: FakeClient(host, models=[CHAT, EMBED]))
    client = make_client(monkeypatch)
    body = client.get("/v2/system/ollama/status").json()
    assert body["all_ready"] is True


def test_install_route_returns_202_and_job(monkeypatch):
    use(lambda host: FakeClient(host))
    client = make_client(monkeypatch)
    res = client.post("/v2/system/ollama/install", json={})
    assert res.status_code == 202
    job_id = res.json()["job_id"]
    assert client.get(f"/v2/system/ollama/jobs/{job_id}").status_code == 200


def test_install_route_defaults_to_configured_model(monkeypatch):
    use(lambda host: FakeClient(host))
    client = make_client(monkeypatch)
    res = client.post("/v2/system/ollama/install")
    assert res.status_code == 202
    assert res.json()["model"] == CHAT


def test_unknown_job_is_404(monkeypatch):
    client = make_client(monkeypatch)
    assert client.get("/v2/system/ollama/jobs/does-not-exist").status_code == 404
