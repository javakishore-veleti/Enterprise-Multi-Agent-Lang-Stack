"""v2 patient search: default 100 rows, criteria, and refine flag (offline)."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from routers import v2_patients_search

PATIENTS = [
    {"name": "PatientJohn", "first_name": "John", "last_name": "Smith", "blood_group": "A+"},
    {"name": "PatientEmma", "first_name": "Emma", "last_name": "Brown", "blood_group": "O-"},
]
DIAGNOSES = {
    "PatientJohn": [{"diagnosis_name": "Hypertension", "diagnosis_code": "I10", "diagnosis_title": None}],
    "PatientEmma": [{"diagnosis_name": "Asthma", "diagnosis_code": "J45", "diagnosis_title": None}],
}


class FakeOntology:
    def get_patients(self):
        return PATIENTS

    def get_patient_diagnoses(self, name):
        return {"patient": name, "diagnoses": DIAGNOSES[name]}


def _client(monkeypatch, patients=None):
    onto = FakeOntology()
    if patients is not None:
        onto.get_patients = lambda: patients
    monkeypatch.setattr(v2_patients_search, "get_ontology", lambda: onto)
    app = FastAPI()
    app.include_router(v2_patients_search.router)
    return TestClient(app)


def test_no_criteria_returns_all_when_under_default(monkeypatch):
    body = _client(monkeypatch).get("/v2/patients/search").json()
    assert body["criteria_applied"] is False
    assert body["total_matches"] == 2
    assert body["refine_required"] is False
    assert [p["name"] for p in body["items"]] == ["PatientEmma", "PatientJohn"]


def test_name_criteria_matches_patient_name_and_person_name(monkeypatch):
    client = _client(monkeypatch)
    assert client.get("/v2/patients/search", params={"name": "john"}).json()["total_matches"] == 1
    assert client.get("/v2/patients/search", params={"name": "brown"}).json()["items"][0]["name"] == "PatientEmma"


def test_blood_group_and_diagnosis_criteria(monkeypatch):
    client = _client(monkeypatch)
    assert client.get("/v2/patients/search", params={"blood_group": "o-"}).json()["total_matches"] == 1
    body = client.get("/v2/patients/search", params={"diagnosis": "I10"}).json()
    assert [p["name"] for p in body["items"]] == ["PatientJohn"]


def test_more_than_default_rows_needs_refining(monkeypatch):
    many = [{"name": f"P{i:03d}", "first_name": None, "last_name": None, "blood_group": None} for i in range(150)]
    body = _client(monkeypatch, many).get("/v2/patients/search").json()
    assert body["total_matches"] == 150
    assert body["returned"] == 100
    assert body["refine_required"] is True
