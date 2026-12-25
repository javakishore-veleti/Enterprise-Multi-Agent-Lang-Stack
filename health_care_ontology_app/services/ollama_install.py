"""Check and install the Ollama models the app needs.

Where the models go is set by OLLAMA_DEPLOYMENT:
- local (default): the Ollama at OLLAMA_LOCAL_URL.
- each_node: every URL in OLLAMA_NODE_URLS.
- dedicated_server: the one Ollama at OLLAMA_SERVER_URL (an error if it is empty).
An unknown value falls back to local and the status says so.

Installs use the Ollama API (`pull`), not a shell command, so they can target a
host. Each install runs in a background thread and is tracked in memory.
"""

from __future__ import annotations

import threading
import time
import uuid
from typing import Any, Callable

import ollama

DEPLOYMENTS = ("local", "each_node", "dedicated_server")
PROGRESS_LINES = 20

_jobs: dict[str, dict[str, Any]] = {}
_lock = threading.Lock()

# Injected in tests. Returns an object with list() and pull().
ClientFactory = Callable[[str], Any]


def _client(host: str) -> Any:
    return ollama.Client(host=host)


_client_factory: ClientFactory = _client


def set_client_factory(factory: ClientFactory | None) -> None:
    global _client_factory
    _client_factory = factory or _client


def _resolve(settings: dict) -> tuple[str, list[str], str | None]:
    """Return (deployment in effect, target URLs, note or error)."""
    mode = str(settings.get("ollama_deployment", "local")).lower()
    if mode == "each_node":
        urls = [u for u in settings.get("ollama_node_urls", []) if u]
        if not urls:
            return mode, [], "OLLAMA_NODE_URLS is empty; no nodes to check."
        return mode, urls, None
    if mode == "dedicated_server":
        url = str(settings.get("ollama_server_url", "")).strip()
        if not url:
            return mode, [], "OLLAMA_SERVER_URL is empty; set it to use a dedicated Ollama server."
        return mode, [url], None
    if mode == "local":
        return mode, [settings.get("ollama_local_url", "http://127.0.0.1:11434")], None
    local = settings.get("ollama_local_url", "http://127.0.0.1:11434")
    return "local", [local], f"Unknown OLLAMA_DEPLOYMENT '{mode}'; using local."


def targets(settings: dict) -> list[str]:
    return _resolve(settings)[1]


def _model_names(listing: Any) -> list[str]:
    items = listing.get("models", []) if isinstance(listing, dict) else getattr(listing, "models", [])
    names = []
    for m in items or []:
        name = m.get("model") or m.get("name") if isinstance(m, dict) else (getattr(m, "model", None) or getattr(m, "name", None))
        if name:
            names.append(str(name))
    return names


def _has(installed: list[str], model: str) -> bool:
    if model in installed:
        return True
    # "qwen2.5" and "qwen2.5:latest" name the same model.
    return any(name == f"{model}:latest" or model == f"{name}:latest" for name in installed)


def _check_one(url: str, chat_model: str, embed_model: str) -> dict[str, Any]:
    try:
        installed = _model_names(_client_factory(url).list())
    except Exception as exc:
        return {"url": url, "reachable": False, "models": [], "chat_model_present": False,
                "embedding_model_present": False, "error": f"{type(exc).__name__}: {exc}"}
    return {"url": url, "reachable": True, "models": installed,
            "chat_model_present": _has(installed, chat_model),
            "embedding_model_present": _has(installed, embed_model), "error": None}


def check_status(settings: dict) -> dict[str, Any]:
    mode, urls, note = _resolve(settings)
    chat_model = settings.get("ollama_model", "qwen2.5:latest")
    embed_model = settings.get("embedding_model", "nomic-embed-text:latest")
    nodes = [_check_one(u, chat_model, embed_model) for u in urls]
    return {
        "deployment": mode,
        "note": note,
        "chat_model": chat_model,
        "embedding_model": embed_model,
        "test_model": settings.get("ollama_test_model", "qwen2.5:0.5b"),
        "nodes": nodes,
        "all_ready": bool(nodes) and all(n["reachable"] and n["chat_model_present"] and n["embedding_model_present"] for n in nodes),
    }


def _public(job: dict[str, Any]) -> dict[str, Any]:
    return {k: (list(v) if isinstance(v, list) else v) for k, v in job.items() if k != "_key"}


def _run(job_id: str, model: str, urls: list[str]) -> None:
    for url in urls:
        _set_target(job_id, url, "running")
        try:
            for part in _client_factory(url).pull(model, stream=True):
                status = part.get("status") if isinstance(part, dict) else getattr(part, "status", "")
                _append_progress(job_id, url, str(status or ""))
            _set_target(job_id, url, "completed")
        except Exception as exc:
            _set_target(job_id, url, "failed", error=f"{type(exc).__name__}: {exc}")
    with _lock:
        job = _jobs[job_id]
        failed = [t for t in job["targets"] if t["status"] == "failed"]
        job["status"] = "failed" if failed else "completed"
        job["finished_at"] = time.time()


def _set_target(job_id: str, url: str, status: str, error: str | None = None) -> None:
    with _lock:
        for t in _jobs[job_id]["targets"]:
            if t["url"] == url:
                t["status"] = status
                if error:
                    t["error"] = error


def _append_progress(job_id: str, url: str, line: str) -> None:
    if not line:
        return
    with _lock:
        for t in _jobs[job_id]["targets"]:
            if t["url"] == url:
                t["progress"] = (t["progress"] + [line])[-PROGRESS_LINES:]


def start_install(model: str, settings: dict) -> dict[str, Any]:
    """Start a pull on every target in the deployment. Returns the job.

    If an install of the same model to the same targets is already running, that
    job is returned instead of starting another.
    """
    mode, urls, note = _resolve(settings)
    model = (model or settings.get("ollama_model", "qwen2.5:latest")).strip()
    key = (model, tuple(urls))
    with _lock:
        for job in _jobs.values():
            if job["_key"] == key and job["status"] == "running":
                return _public(job)
        job_id = uuid.uuid4().hex
        job = {
            "_key": key,
            "job_id": job_id,
            "model": model,
            "deployment": mode,
            "note": note,
            "status": "running" if urls else "failed",
            "started_at": time.time(),
            "finished_at": None,
            "targets": [{"url": u, "status": "queued", "progress": [], "error": None} for u in urls],
            "error": None if urls else (note or "No Ollama target configured."),
        }
        _jobs[job_id] = job
    if not urls:
        with _lock:
            _jobs[job_id]["finished_at"] = time.time()
        return _public(job)
    threading.Thread(target=_run, args=(job_id, model, urls), daemon=True).start()
    with _lock:
        return _public(_jobs[job_id])


def _self_test_target(job_id: str, url: str, model: str) -> None:
    """Pull the test model if missing, send one prompt, then remove it if the test pulled it."""
    client = _client_factory(url)
    try:
        listing = client.list()
        installed = _model_names(listing)
        pulled_here = not _has(installed, model)
        if pulled_here:
            _append_progress(job_id, url, f"pulling {model}")
            for part in client.pull(model, stream=True):
                status = part.get("status") if isinstance(part, dict) else getattr(part, "status", "")
                _append_progress(job_id, url, str(status or ""))
        else:
            _append_progress(job_id, url, f"{model} already installed; not pulled")
        _append_progress(job_id, url, "sending a test prompt")
        reply = client.generate(model=model, prompt="Reply with the word OK.", options={"num_predict": 8})
        text = (reply.get("response") if isinstance(reply, dict) else getattr(reply, "response", "")) or ""
        with _lock:
            for t in _jobs[job_id]["targets"]:
                if t["url"] == url:
                    t["generated"] = text.strip()[:200]
        if not text.strip():
            raise RuntimeError("the model returned an empty reply")
        if pulled_here:
            _append_progress(job_id, url, f"removing {model} (the test pulled it)")
            client.delete(model)
        _set_target(job_id, url, "completed")
    except Exception as exc:
        _set_target(job_id, url, "failed", error=f"{type(exc).__name__}: {exc}")


def _run_self_test(job_id: str, model: str, urls: list[str]) -> None:
    for url in urls:
        _set_target(job_id, url, "running")
        _self_test_target(job_id, url, model)
    with _lock:
        job = _jobs[job_id]
        failed = [t for t in job["targets"] if t["status"] == "failed"]
        job["status"] = "failed" if failed else "completed"
        job["finished_at"] = time.time()


def start_self_test(settings: dict) -> dict[str, Any]:
    """Pull the small test model where it is missing, prove it answers, and remove it again.

    Runs on every target in the deployment. Returns a job with per-target results.
    """
    mode, urls, note = _resolve(settings)
    model = str(settings.get("ollama_test_model", "qwen2.5:0.5b")).strip()
    key = ("self-test", model, tuple(urls))
    with _lock:
        for job in _jobs.values():
            if job["_key"] == key and job["status"] == "running":
                return _public(job)
        job_id = uuid.uuid4().hex
        job = {
            "_key": key,
            "kind": "self_test",
            "job_id": job_id,
            "model": model,
            "deployment": mode,
            "note": note,
            "status": "running" if urls else "failed",
            "started_at": time.time(),
            "finished_at": None,
            "targets": [{"url": u, "status": "queued", "progress": [], "error": None, "generated": None} for u in urls],
            "error": None if urls else (note or "No Ollama target configured."),
        }
        _jobs[job_id] = job
    if not urls:
        with _lock:
            _jobs[job_id]["finished_at"] = time.time()
        return _public(job)
    threading.Thread(target=_run_self_test, args=(job_id, model, urls), daemon=True).start()
    with _lock:
        return _public(_jobs[job_id])


def get_job(job_id: str) -> dict[str, Any] | None:
    with _lock:
        job = _jobs.get(job_id)
        return _public(job) if job else None
