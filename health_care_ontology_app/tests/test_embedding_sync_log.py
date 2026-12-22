"""Embedding sync history: log store and /embedding/sync routes (offline)."""

from __future__ import annotations

import json

import pytest

import routers.embedding as embedding_routes
from services import embedding_sync_log


@pytest.fixture
def log_file(tmp_path, monkeypatch):
    path = tmp_path / "embedding_sync_log.json"
    monkeypatch.setattr(embedding_sync_log, "_log_path", lambda: path)
    return path


class FakeEmbeddingService:
    def __init__(self, result=None, error=None):
        self._result = result
        self._error = error

    def synchronize_embeddings(self, incremental: bool = True):
        if self._error:
            raise self._error
        return self._result


def _ok_result(**overrides):
    base = {
        "total_documents": 10,
        "successful": 6,
        "failed": 0,
        "skipped": 4,
        "incremental": True,
        "results": [],
    }
    base.update(overrides)
    return base


def test_record_and_list_newest_first(log_file):
    embedding_sync_log.record_sync_run({"status": "success", "mode": "full"})
    embedding_sync_log.record_sync_run({"status": "error", "mode": "incremental"})

    runs = embedding_sync_log.list_sync_runs()
    assert [r["status"] for r in runs] == ["error", "success"]
    assert all(r["id"] for r in runs)
    assert json.loads(log_file.read_text(encoding="utf-8"))[0]["status"] == "success"


def test_corrupt_log_is_treated_as_empty(log_file):
    log_file.write_text("{not json", encoding="utf-8")
    assert embedding_sync_log.list_sync_runs() == []
    embedding_sync_log.record_sync_run({"status": "success"})
    assert len(embedding_sync_log.list_sync_runs()) == 1


def test_sync_route_records_success(client, log_file, monkeypatch):
    monkeypatch.setattr(
        embedding_routes, "get_embedding_service", lambda: FakeEmbeddingService(_ok_result())
    )

    resp = client.post("/embedding/sync")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "success"
    assert body["processed"] == 6 and body["skipped"] == 4

    run = client.get("/embedding/sync/log").json()["runs"][0]
    assert run["id"] == body["sync_id"]
    assert run["mode"] == "incremental"
    assert run["total_documents"] == 10
    assert run["error"] is None


def test_sync_route_records_failure(client, log_file, monkeypatch):
    monkeypatch.setattr(
        embedding_routes,
        "get_embedding_service",
        lambda: FakeEmbeddingService(error=RuntimeError("ollama down")),
    )

    resp = client.post("/embedding/sync?force=true")
    assert resp.status_code == 503

    run = client.get("/embedding/sync/log").json()["runs"][0]
    assert run["status"] == "error"
    assert run["mode"] == "full"
    assert run["error"] == "ollama down"


def test_sync_log_limit_validation(client, log_file):
    assert client.get("/embedding/sync/log?limit=0").status_code == 422
