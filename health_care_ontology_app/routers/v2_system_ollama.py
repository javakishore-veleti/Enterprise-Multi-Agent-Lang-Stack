"""v2: check and install the Ollama models the app needs. See services/ollama_install.py."""

import json
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from core.auth import verify_api_key
from core.config import get_settings
from services import ollama_install, ollama_server

router = APIRouter(prefix="/v2/system/ollama", tags=["v2 system"], dependencies=[Depends(verify_api_key)])


class InstallBody(BaseModel):
    model: str | None = Field(default=None, max_length=200)


@router.get("/status")
def status():
    return ollama_install.check_status(get_settings())


@router.post("/install", status_code=202)
def install(body: InstallBody | None = None):
    model = (body.model if body and body.model else get_settings()["ollama_model"])
    return ollama_install.start_install(model, get_settings())


@router.get("/jobs/{job_id}")
def job(job_id: str):
    found = ollama_install.get_job(job_id)
    if found is None:
        raise HTTPException(status_code=404, detail="Unknown install job")
    return found


@router.post("/self-test", status_code=202)
def self_test():
    """Install check: pull the small test model where missing, prove it answers, remove it if the test pulled it."""
    return ollama_install.start_self_test(get_settings())


@router.get("/servers")
def servers():
    """Each configured Ollama server: running or not, and its models. One accordion per server on the page."""
    return {"servers": ollama_server.status(get_settings())}


@router.get("/gate-benchmark")
def gate_benchmark():
    """Latest question-gate benchmark (scripts/bench_gate.py). Read-only."""
    path = Path(__file__).resolve().parents[1] / "scripts" / "bench_gate_results.json"
    if not path.exists():
        raise HTTPException(status_code=404, detail="No benchmark results yet. Run scripts/bench_gate.py.")
    return json.loads(path.read_text(encoding="utf-8"))


@router.get("/chat-models")
def chat_models():
    """Installed Ollama models that can chat (embedding models are left out), and the default."""
    from services import ollama_models
    from services.patient_agent_common import default_model

    settings = get_settings()
    return {"default": default_model(), "models": ollama_models.chat_models(settings["ollama_local_url"])}


@router.post("/servers/{server_id}/start", status_code=202)
def start_server(server_id: str):
    """Start the server through scripts/ollama/start_ollama.sh. Returns at once; poll /servers."""
    try:
        return ollama_server.start(get_settings(), server_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=f"unknown Ollama server: {server_id}") from exc
