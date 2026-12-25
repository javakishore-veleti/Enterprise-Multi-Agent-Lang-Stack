"""Ollama servers: status, start through the shell script, and the routes (offline; the daemon test uses a fake ollama)."""

import json
import os
import subprocess
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from core.auth import verify_api_key
from routers import v2_system_ollama
from services import ollama_server

SCRIPT = Path(ollama_server.SCRIPT)


def settings(tmp_path, url="http://127.0.0.1:1"):
    return {"ollama_local_url": url, "system_runtime_dir": str(tmp_path / "runtime")}


class FakeResponse:
    def __init__(self, body):
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return self.body


def test_unreachable_server_is_not_running(tmp_path):
    [server] = ollama_server.status(settings(tmp_path))
    assert server["id"] == "local"
    assert server["running"] is False
    assert server["models"] == []
    assert server["log_path"].endswith("ollama/local.log")


def test_running_server_lists_its_models(monkeypatch, tmp_path):
    body = json.dumps({"models": [{"name": "qwen2.5:latest"}, {"name": "nomic-embed-text:latest"}]}).encode()
    monkeypatch.setattr(ollama_server.urllib.request, "urlopen", lambda url, timeout: FakeResponse(body))
    running, models = ollama_server.probe("http://127.0.0.1:11434")
    assert running is True
    assert models == ["qwen2.5:latest", "nomic-embed-text:latest"]


def test_start_unknown_server_is_key_error(tmp_path):
    try:
        ollama_server.start(settings(tmp_path), "nope")
    except KeyError:
        return
    raise AssertionError("expected KeyError")


def test_start_does_nothing_when_already_running(monkeypatch, tmp_path):
    monkeypatch.setattr(ollama_server, "probe", lambda url: (True, []))
    called = []
    monkeypatch.setattr(ollama_server.subprocess, "run", lambda *a, **k: called.append(a))
    out = ollama_server.start(settings(tmp_path), "local")
    assert out["running"] is True and out["started"] is False
    assert called == []


def test_start_launches_the_script_detached_with_ollama_host(monkeypatch, tmp_path):
    monkeypatch.setattr(ollama_server, "probe", lambda url: (False, []))
    seen = {}

    def fake_run(args, **kwargs):
        seen["args"] = args
        seen.update(kwargs)
        return subprocess.CompletedProcess(args, 0)

    monkeypatch.setattr(ollama_server.subprocess, "run", fake_run)
    out = ollama_server.start(settings(tmp_path, "http://127.0.0.1:11434"), "local")
    assert out == {"started": True, "running": False, "message": "Ollama is starting. This can take a few seconds."}
    assert seen["args"][0] == "/bin/bash" and seen["args"][1] == str(SCRIPT)
    assert seen["start_new_session"] is True
    assert seen["env"]["OLLAMA_HOST"] == "127.0.0.1:11434"


def test_start_reports_a_failed_script(monkeypatch, tmp_path):
    monkeypatch.setattr(ollama_server, "probe", lambda url: (False, []))
    monkeypatch.setattr(ollama_server.subprocess, "run", lambda args, **k: subprocess.CompletedProcess(args, 1))
    out = ollama_server.start(settings(tmp_path), "local")
    assert out["started"] is False
    assert "failed" in out["message"]


def test_script_syntax_is_valid():
    assert subprocess.run(["/bin/bash", "-n", str(SCRIPT)], capture_output=True).returncode == 0


def test_script_starts_a_daemon_and_exits(tmp_path):
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    fake = fake_bin / "ollama"
    fake.write_text("#!/bin/bash\nsleep 30\n")
    fake.chmod(0o755)
    log, pid_file = tmp_path / "ollama.log", tmp_path / "ollama.pid"
    env = {**os.environ, "PATH": f"{fake_bin}:{os.environ['PATH']}"}
    done = subprocess.run(["/bin/bash", str(SCRIPT), str(log), str(pid_file)], env=env, timeout=10)
    assert done.returncode == 0
    pid = int(pid_file.read_text().strip())
    try:
        os.kill(pid, 0)  # the daemon is still alive after the script exited
        assert "starting ollama serve" in log.read_text()
    finally:
        os.kill(pid, 15)


def test_script_reports_missing_ollama(tmp_path):
    env = {"PATH": "/usr/bin:/bin"}
    fake_empty = tmp_path / "empty"
    fake_empty.mkdir()
    env["PATH"] = str(fake_empty)
    log = tmp_path / "ollama.log"
    done = subprocess.run(["/bin/bash", str(SCRIPT), str(log), str(tmp_path / "p.pid")], env=env, timeout=10)
    assert done.returncode == 1
    assert "not installed" in log.read_text()


def test_routes_list_servers_and_reject_unknown(monkeypatch, tmp_path):
    app = FastAPI()
    app.include_router(v2_system_ollama.router)
    app.dependency_overrides[verify_api_key] = lambda: None
    monkeypatch.setattr(v2_system_ollama, "get_settings", lambda: settings(tmp_path))
    client = TestClient(app)
    body = client.get("/v2/system/ollama/servers").json()
    assert body["servers"][0]["id"] == "local"
    assert client.post("/v2/system/ollama/servers/nope/start").status_code == 404
