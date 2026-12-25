"""Local Ollama servers: status, and start through a shell script that runs the server as a daemon.

Python only launches scripts/ollama/start_ollama.sh. That script starts `ollama serve` in the background and
exits, so this process does not hold the server. Each server is listed by id, so the page can show one
accordion per server.
"""

from __future__ import annotations

import json
import os
import subprocess
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "ollama" / "start_ollama.sh"
START_TIMEOUT_SECONDS = 20


def server_defs(settings: dict) -> list[dict]:
    """The servers this app knows about. Add more here when another Ollama server is used."""
    return [{"id": "local", "name": "Local Ollama", "url": settings["ollama_local_url"]}]


def _find(settings: dict, server_id: str) -> dict:
    for server in server_defs(settings):
        if server["id"] == server_id:
            return server
    raise KeyError(server_id)


def _log_path(settings: dict, server_id: str) -> Path:
    return Path(settings["system_runtime_dir"]) / "ollama" / f"{server_id}.log"


def _pid_path(settings: dict, server_id: str) -> Path:
    return Path(settings["system_runtime_dir"]) / "ollama" / f"{server_id}.pid"


def probe(url: str) -> tuple[bool, list[str]]:
    """(running, model names). Asks the server's /api/tags; an unreachable server is not running."""
    try:
        with urllib.request.urlopen(url.rstrip("/") + "/api/tags", timeout=2) as resp:
            data = json.loads(resp.read() or b"{}")
    except (urllib.error.URLError, OSError, ValueError):
        return False, []
    models = [m.get("name", "") for m in data.get("models", []) if isinstance(m, dict) and m.get("name")]
    return True, models


def status(settings: dict) -> list[dict]:
    out = []
    for server in server_defs(settings):
        running, models = probe(server["url"])
        out.append({
            "id": server["id"],
            "name": server["name"],
            "url": server["url"],
            "running": running,
            "models": models,
            "log_path": str(_log_path(settings, server["id"])),
            "script_path": str(SCRIPT),
        })
    return out


def start(settings: dict, server_id: str) -> dict:
    """Launch the start script if the server is not running. Returns at once; poll status to see it come up.

    Raises KeyError for an unknown server id.
    """
    server = _find(settings, server_id)
    running, _ = probe(server["url"])
    if running:
        return {"started": False, "running": True, "message": "Ollama is already running."}
    log = _log_path(settings, server_id)
    pid = _pid_path(settings, server_id)
    log.parent.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "OLLAMA_HOST": urlparse(server["url"]).netloc or "127.0.0.1:11434"}
    try:
        result = subprocess.run(
            ["/bin/bash", str(SCRIPT), str(log), str(pid)],
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
            timeout=START_TIMEOUT_SECONDS,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return {"started": False, "running": False, "message": f"The start script did not finish. Check the log at {log}."}
    if result.returncode != 0:
        return {"started": False, "running": False, "message": f"The start script failed. Check the log at {log}."}
    return {"started": True, "running": False, "message": "Ollama is starting. This can take a few seconds."}
