import re
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from owlready2 import World

from core.config import get_settings
from services import embedding_sync_v2 as sync_v2
from routers.v2_ontology_embeddings import router as v2_router
from services.embedding_sync_v2 import NODE_LABEL, OntologyEmbeddingSyncV2

ORIGINAL_OWL = Path(get_settings()["project_root"]) / get_settings()["owl_file"]
MULTI_OWL = Path(get_settings()["project_root"]) / get_settings()["owl_multi_million_file"]


def _count(path):
    world = World()
    onto = world.get_ontology(str(path)).load()
    return len(list(onto.classes())), len(list(onto.individuals()))


# =====================================================
# OWL COPY
# =====================================================

def test_multi_million_owl_has_no_individuals_and_same_classes():
    if not MULTI_OWL.exists():
        pytest.skip("multi-million OWL copy not generated yet")
    if not ORIGINAL_OWL.exists():
        pytest.skip("original OWL file not found")

    original_classes, _ = _count(ORIGINAL_OWL)
    copy_classes, copy_individuals = _count(MULTI_OWL)

    assert copy_individuals == 0
    assert copy_classes == original_classes


# =====================================================
# FAKE NEO4J
# =====================================================

class FakeRecord(dict):
    def get(self, key, default=None):
        return dict.get(self, key, default)

    def __getitem__(self, key):
        return dict.__getitem__(self, key)


class FakeResult:
    def __init__(self, rows):
        self._rows = rows

    def single(self):
        return self._rows[0] if self._rows else None

    def __iter__(self):
        return iter(self._rows)


class FakeSession:
    def __init__(self, store):
        self.store = store

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def run(self, query, **params):
        q = " ".join(query.split())
        self.store["queries"].append(q)
        if "SHOW VECTOR INDEXES" in q:
            return FakeResult([FakeRecord(count=1 if self.store["index"] else 0)])
        if "CREATE VECTOR INDEX" in q:
            self.store["index"] = True
            return FakeResult([])
        if "MERGE" in q:
            self.store["nodes"][params["name"]] = params["embedding"]
            return FakeResult([])
        if "RETURN n.name AS name" in q:
            return FakeResult(
                [FakeRecord(name=n) for n, e in self.store["nodes"].items() if e is not None]
            )
        if "RETURN count(n) AS count" in q:
            return FakeResult(
                [FakeRecord(count=sum(1 for e in self.store["nodes"].values() if e is not None))]
            )
        raise AssertionError(f"unexpected query: {q}")


class FakeDriver:
    def __init__(self):
        self.store = {"nodes": {}, "index": False, "queries": []}
        self.closed = False

    def session(self, database=None):
        return FakeSession(self.store)

    def close(self):
        self.closed = True


def _make_service(monkeypatch, fail_on=None, driver=None):
    if not MULTI_OWL.exists():
        pytest.skip("multi-million OWL copy not generated yet")

    driver = driver or FakeDriver()
    svc = OntologyEmbeddingSyncV2(owl_path=str(MULTI_OWL), driver=driver, database="neo4j")
    calls = {"n": 0}

    def fake_embedding(text):
        calls["n"] += 1
        if fail_on and fail_on in text.splitlines()[0]:
            raise RuntimeError("ollama down")
        return [0.1] * 768

    monkeypatch.setattr(svc, "generate_embedding", fake_embedding)
    svc.calls = calls
    return svc


def test_sync_incremental_skips_existing_and_force_reembeds(monkeypatch):
    svc = _make_service(monkeypatch)
    total = len(svc.extract_annotations())

    first = svc.sync(force=False)
    assert first["status"] == "completed"
    assert first["processed"] == total
    assert first["skipped"] == 0
    assert first["failed"] == 0
    assert svc.calls["n"] == total
    assert svc.driver.store["index"] is True

    second = svc.sync(force=False)
    assert second["processed"] == 0
    assert second["skipped"] == total
    assert svc.calls["n"] == total  # no new embedding calls

    forced = svc.sync(force=True)
    assert forced["processed"] == total
    assert forced["skipped"] == 0
    assert svc.calls["n"] == 2 * total


def test_sync_writes_only_v2_label_and_index(monkeypatch):
    svc = _make_service(monkeypatch)
    svc.sync()
    queries = svc.driver.store["queries"]
    assert any(f"MERGE (n:{NODE_LABEL}" in q for q in queries)
    assert any(f"FOR (n:{NODE_LABEL})" in q for q in queries)
    assert not any(re.search(r":OntologyConcept\b", q) for q in queries)
    assert "multi_million_ontology_concept_embeddings" in " ".join(queries)


def test_sync_counts_failures_and_reports_partial(monkeypatch):
    svc = _make_service(monkeypatch, fail_on="Class: Patient")
    total = len(svc.extract_annotations())

    result = svc.sync(force=True)

    assert result["failed"] == 1
    assert result["processed"] == total - 1
    assert result["status"] == "completed_with_errors"
    assert "Patient" not in svc.driver.store["nodes"]


def test_sync_result_shape(monkeypatch):
    svc = _make_service(monkeypatch)
    result = svc.sync()
    assert set(result) == {
        "status", "processed", "failed", "skipped", "duration_seconds", "started_at"
    }
    assert isinstance(result["duration_seconds"], float)
    assert result["started_at"].endswith("+00:00")


def test_run_sync_v2_closes_driver(monkeypatch):
    if not MULTI_OWL.exists():
        pytest.skip("multi-million OWL copy not generated yet")
    driver = FakeDriver()
    monkeypatch.setattr(sync_v2, "GraphDatabase", type("G", (), {"driver": staticmethod(lambda *a, **k: driver)}))
    monkeypatch.setattr(OntologyEmbeddingSyncV2, "generate_embedding", lambda self, t: [0.0] * 768)

    result = sync_v2.run_sync_v2(force=True)

    assert result["status"] == "completed"
    assert driver.closed is True


# =====================================================
# ROUTES
# =====================================================

@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(v2_router)
    return TestClient(app)


def test_status_route_returns_payload(client, monkeypatch):
    payload = {
        "owl_file": "x.owl",
        "label": "MultiMillionOntologyConcept",
        "vector_index": "multi_million_ontology_concept_embeddings",
        "concept_count": 75,
        "embedded_count": 0,
    }
    monkeypatch.setattr("routers.v2_ontology_embeddings.status_v2", lambda: payload)
    r = client.get("/v2/embedding/status")
    assert r.status_code == 200
    assert r.json() == payload


def test_status_route_503_without_stack_trace(client, monkeypatch):
    def boom():
        raise RuntimeError("secret-internal-detail")
    monkeypatch.setattr("routers.v2_ontology_embeddings.status_v2", boom)
    r = client.get("/v2/embedding/status")
    assert r.status_code == 503
    assert "secret-internal-detail" not in r.text
    assert "Traceback" not in r.text


def test_sync_route_passes_force_flag(client, monkeypatch):
    seen = {}

    def fake_sync(force=False):
        seen["force"] = force
        return {
            "status": "completed",
            "processed": 1,
            "failed": 0,
            "skipped": 0,
            "duration_seconds": 0.1,
            "started_at": "2026-01-01T00:00:00+00:00",
        }

    monkeypatch.setattr("routers.v2_ontology_embeddings.run_sync_v2", fake_sync)
    r = client.post("/v2/embedding/sync?force=true")
    assert r.status_code == 200
    assert seen["force"] is True
    assert r.json()["status"] == "completed"

    r = client.post("/v2/embedding/sync")
    assert seen["force"] is False


def test_sync_route_503_on_exception(client, monkeypatch):
    def boom(force=False):
        raise ConnectionError("neo4j unreachable")
    monkeypatch.setattr("routers.v2_ontology_embeddings.run_sync_v2", boom)
    r = client.post("/v2/embedding/sync")
    assert r.status_code == 503
    assert "neo4j unreachable" not in r.text
    assert "ConnectionError" in r.json()["detail"]
