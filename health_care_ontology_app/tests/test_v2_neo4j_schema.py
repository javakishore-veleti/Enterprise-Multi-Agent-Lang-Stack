"""GET /v2/neo4j/schema: labels, properties, relationships and counts from a fake Neo4j (offline)."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from core.auth import verify_api_key
from routers import v2_neo4j_schema
from services import patient_agent_v2


def fake_run(counts):
    def run(cypher, params):
        if "db.labels" in cypher:
            return [{"label": "Patient"}, {"label": "Diagnosis"}]
        if "relationshipTypes" in cypher:
            return [{"relationshipType": "HAS_DIAGNOSIS"}]
        if "nodeTypeProperties" in cypher:
            return [
                {"nodeType": ":`Patient`", "propertyName": "patient_id"},
                {"nodeType": ":`Diagnosis`", "propertyName": "code"},
            ]
        if cypher.startswith("MATCH (n:`"):
            label = cypher.split("`")[1]
            return [{"n": counts[label]}]
        raise AssertionError(f"unexpected query: {cypher}")
    return run


def test_schema_view_has_labels_relationships_and_counts():
    patient_agent_v2._SCHEMA_CACHE.update({"at": 0.0, "value": None})
    view = v2_neo4j_schema.build_schema_view(fake_run({"Patient": 10000, "Diagnosis": 6}))
    assert view == {
        "labels": {"Patient": ["patient_id"], "Diagnosis": ["code"]},
        "relationships": ["HAS_DIAGNOSIS"],
        "counts": {"Patient": 10000, "Diagnosis": 6},
    }


def test_route_returns_the_view_and_503_on_failure(monkeypatch):
    app = FastAPI()
    app.dependency_overrides[verify_api_key] = lambda: None
    app.include_router(v2_neo4j_schema.router)
    client = TestClient(app)

    monkeypatch.setattr(v2_neo4j_schema, "build_schema_view", lambda run: {"labels": {}, "relationships": [], "counts": {}})
    assert client.get("/v2/neo4j/schema").json() == {"labels": {}, "relationships": [], "counts": {}}

    def down(run):
        raise ConnectionError("neo4j down")
    monkeypatch.setattr(v2_neo4j_schema, "build_schema_view", down)
    r = client.get("/v2/neo4j/schema")
    assert r.status_code == 503 and "neo4j down" in r.json()["detail"]
