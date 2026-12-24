"""Neo4j patient search: criteria checks, 1000-row cap, truncation flag (offline)."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from routers import v2_neo4j_patients_search
from services import patient_search


REAL_SEARCH = patient_search.search_patients


def _client(monkeypatch, rows):
    captured = {}

    def fake_search(criteria, **_):
        captured["criteria"] = criteria
        return REAL_SEARCH(criteria, session_runner=lambda cypher, params: rows)

    monkeypatch.setattr(v2_neo4j_patients_search.patient_search, "search_patients", fake_search)
    app = FastAPI()
    app.include_router(v2_neo4j_patients_search.router)
    return TestClient(app), captured


def test_requires_at_least_one_criterion(monkeypatch):
    client, _ = _client(monkeypatch, [])
    assert client.get("/v2/neo4j/patients/search").status_code == 400
    assert client.get("/v2/neo4j/patients/search", params={"name": "  "}).status_code == 400


def test_criteria_are_passed_trimmed(monkeypatch):
    client, captured = _client(monkeypatch, [])
    client.get("/v2/neo4j/patients/search", params={"name": " John ", "branch_code": "BR1"})
    assert captured["criteria"]["name"] == " John "
    assert patient_search.normalise_criteria(captured["criteria"])["name"] == "John"


def test_caps_at_1000_and_flags_truncation(monkeypatch):
    rows = [{"patient_id": f"P{i:07d}"} for i in range(1001)]
    body = _client(monkeypatch, rows)[0].get("/v2/neo4j/patients/search", params={"name": "x"}).json()
    assert body["returned"] == 1000
    assert body["truncated"] is True
    assert body["max_rows"] == 1000


def test_small_result_not_truncated(monkeypatch):
    rows = [{"patient_id": "P1"}, {"patient_id": "P2"}]
    body = _client(monkeypatch, rows)[0].get("/v2/neo4j/patients/search", params={"name": "x"}).json()
    assert body["returned"] == 2
    assert body["truncated"] is False


def test_limit_parameter_fetches_one_extra_row(monkeypatch):
    seen = {}

    def runner(cypher, params):
        seen.update(params)
        return []

    patient_search.search_patients({"name": "x"}, session_runner=runner)
    assert seen["limit"] == 1001
    assert seen["name"] == "x"


def test_get_patient_returns_row_with_diagnoses():
    rows = [{"patient_id": "P1", "first_name": "Ann", "diagnoses": [{"code": "I10", "name": "HTN"}, {"code": None, "name": None}]}]
    patient = patient_search.get_patient("P1", session_runner=lambda cypher, params: rows)
    assert patient["first_name"] == "Ann"
    assert patient["diagnoses"] == [{"code": "I10", "name": "HTN"}]


def test_get_patient_unknown_returns_none():
    assert patient_search.get_patient("NOPE", session_runner=lambda c, p: [{"patient_id": None}]) is None
    assert patient_search.get_patient("NOPE", session_runner=lambda c, p: []) is None


def test_detail_route_404_for_unknown(monkeypatch):
    monkeypatch.setattr(v2_neo4j_patients_search.patient_search, "get_patient", lambda pid: None)
    app = FastAPI()
    app.include_router(v2_neo4j_patients_search.router)
    assert TestClient(app).get("/v2/neo4j/patients/NOPE").status_code == 404
