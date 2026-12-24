"""v2 generation criteria, async generation jobs and router (offline)."""

from __future__ import annotations

import json
import os
import time
from datetime import datetime
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from core import auth
from routers import v2_generation
from services import generation_criteria, generation_jobs, patients_data
from services.patient_batch_generator import CRITERIA_FILE_NAME, generate_batch

SELECTION = {
    "departments": ["CardiologyDepartment", "OncologyDepartment"],
    "treatments": ["Chemotherapy", "SurgicalTreatment"],
    "record_types": ["InpatientRecord"],
    "lab_tests": ["BloodTest"],
}
NOW = datetime(2026, 12, 24, 9, 30, 5)


@pytest.fixture
def staging(tmp_path, monkeypatch):
    """Point the saved staging location and settings at a tmp folder."""
    location = tmp_path / "staging"
    location.mkdir()
    settings = {
        "patients_default_staging_dir": str(location),
        "patients_archive_dir": str(tmp_path / "archive"),
        "patients_settings_path": str(tmp_path / "patients_data_settings.json"),
        "project_root": str(tmp_path),
        "api_key": "",
    }
    monkeypatch.setattr(patients_data, "get_settings", lambda: settings)
    monkeypatch.setattr(generation_jobs, "JOBS_ROOT", str(tmp_path / "generation_jobs"))
    monkeypatch.setattr(auth, "get_settings", lambda: settings)
    return location


def _request(**overrides):
    body = {"record_count": 25, **SELECTION}
    body.update(overrides)
    return body


def _wait_for(job_id: str, timeout: float = 30.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        job = generation_jobs.get_job(job_id)
        if job["status"] in ("completed", "failed"):
            return job
        time.sleep(0.05)
    raise AssertionError(f"job {job_id} did not finish: {generation_jobs.get_job(job_id)}")


def _read_patients(folder: str) -> list[dict]:
    records = []
    for name in sorted(os.listdir(folder)):
        if name.endswith(".jsonl"):
            with open(os.path.join(folder, name), encoding="utf-8") as fh:
                records.extend(json.loads(line) for line in fh)
    return records


# ---------------------------------------------------------------------------
# Option discovery from the multi-million OWL
# ---------------------------------------------------------------------------

def test_criteria_options_come_from_owl():
    options = generation_criteria.criteria_options()

    assert options["owl_file"] == "healthcare_ontology_multi_million.owl"
    assert options["limits"] == {"max_records": 10000000, "records_per_file": 10000}
    groups = {g["key"]: g for g in options["groups"]}
    assert list(groups) == ["departments", "treatments", "record_types", "lab_tests"]
    assert groups["departments"]["label"] == "Departments"
    assert groups["record_types"]["label"] == "Medical record types"

    departments = {o["name"]: o["label"] for o in groups["departments"]["options"]}
    assert "CardiologyDepartment" in departments
    assert departments["CardiologyDepartment"] == "Cardiology Department"
    names = [o["name"] for o in groups["departments"]["options"]]
    assert names == sorted(names)

    every_name = {o["name"] for g in options["groups"] for o in g["options"]}
    assert "Patient" not in every_name
    assert "Department" not in every_name


def test_humanize_keeps_acronyms_together():
    assert generation_criteria.humanize("ICUDepartment") == "ICU Department"
    assert generation_criteria.humanize("CTScan") == "CT Scan"
    assert generation_criteria.humanize("CardiologyDepartment") == "Cardiology Department"


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("overrides, message", [
    ({"departments": []}, "departments must not be empty"),
    ({"treatments": []}, "treatments must not be empty"),
    ({"record_types": []}, "record_types must not be empty"),
    ({"departments": ["NoSuchDepartment"]}, "Unknown departments option"),
    ({"treatments": ["Patient"]}, "Unknown treatments option"),
    ({"record_count": 0}, "record_count must be between 1 and 10000000"),
    ({"record_count": 10000001}, "record_count must be between 1 and 10000000"),
    ({"record_count": "25"}, "record_count must be an integer"),
])
def test_invalid_requests_are_rejected(overrides, message):
    with pytest.raises(ValueError, match=message):
        generation_criteria.validate_selection(_request(**overrides))


def test_lab_tests_may_be_empty():
    selection = generation_criteria.validate_selection(_request(lab_tests=[]))
    assert selection["lab_tests"] == []


def test_remote_staging_location_is_rejected(staging, monkeypatch):
    monkeypatch.setattr(patients_data, "load_location", lambda: "s3://bucket/staging")
    with pytest.raises(ValueError, match="local staging only"):
        generation_jobs.start_generation(_request())


# ---------------------------------------------------------------------------
# Generator: criteria file and selected values
# ---------------------------------------------------------------------------

def test_generate_writes_criteria_file_and_selected_values(tmp_path):
    selection = generation_criteria.validate_selection(_request())
    criteria = generation_criteria.criteria_document(
        batch_name="2026-12-24-09-30-05",
        requested_at="2026-12-24T09:30:05+00:00",
        record_count=25,
        owl_file="healthcare_ontology_multi_million.owl",
        selection=selection,
    )
    seen_at_first_file: list[bool] = []

    expected_folder = os.path.join(str(tmp_path), "2026-12-24-09-30-05")

    def on_file(files: int, records: int) -> None:
        if files == 1:
            seen_at_first_file.append(os.path.exists(os.path.join(expected_folder, CRITERIA_FILE_NAME)))

    batch = generate_batch(
        25, str(tmp_path), now=NOW, seed=3, batch_size=10,
        departments=selection["departments"],
        treatments=selection["treatments"],
        record_types=selection["record_types"],
        lab_tests=selection["lab_tests"],
        criteria_file=criteria,
        on_file=on_file,
    )
    folder = batch["folder"]

    names = sorted(os.listdir(folder))
    assert names == [
        CRITERIA_FILE_NAME, "patients-0001.jsonl", "patients-0002.jsonl", "patients-0003.jsonl",
    ]
    assert CRITERIA_FILE_NAME.startswith("_")  # Spark's JSON reader ignores it
    assert seen_at_first_file == [True]

    with open(os.path.join(folder, CRITERIA_FILE_NAME), encoding="utf-8") as fh:
        stored = json.load(fh)
    assert stored == {
        "batch_name": "2026-12-24-09-30-05",
        "requested_at": "2026-12-24T09:30:05+00:00",
        "record_count": 25,
        "source": "owl",
        "owl_file": "healthcare_ontology_multi_million.owl",
        "criteria": {
            "departments": ["CardiologyDepartment", "OncologyDepartment"],
            "treatments": ["Chemotherapy", "SurgicalTreatment"],
            "record_types": ["InpatientRecord"],
            "lab_tests": ["BloodTest"],
        },
    }

    records = _read_patients(folder)
    assert len(records) == 25
    assert {r["department"] for r in records} <= set(SELECTION["departments"])
    assert {r["treatment"] for r in records} <= set(SELECTION["treatments"])
    assert {r["record_type"] for r in records} <= set(SELECTION["record_types"])
    assert all(r["patient_id"].startswith("P20261224093005") for r in records)


def test_generate_without_selection_keeps_old_records(tmp_path):
    batch = generate_batch(3, str(tmp_path), now=NOW, seed=1)
    records = _read_patients(batch["folder"])
    assert all("department" not in r for r in records)
    assert not os.path.exists(os.path.join(batch["folder"], CRITERIA_FILE_NAME))


# ---------------------------------------------------------------------------
# Jobs
# ---------------------------------------------------------------------------

def test_job_completes_and_writes_criteria_file(staging):
    snapshot = generation_jobs.start_generation(_request())
    assert snapshot["status"] in ("queued", "running", "completed")
    assert snapshot["record_count"] == 25

    job = _wait_for(snapshot["job_id"])
    assert job["status"] == "completed", job["error"]
    assert job["records_written"] == 25
    assert job["files_written"] == 1
    assert job["error"] is None
    assert job["finished_at"] is not None

    folder = Path(job["folder"])
    assert folder.parent == staging
    assert folder.name == job["batch_name"]
    assert sorted(os.listdir(folder)) == [CRITERIA_FILE_NAME, "patients-0001.jsonl"]
    assert job["criteria_file"] == str(folder / CRITERIA_FILE_NAME)
    records = _read_patients(str(folder))
    assert len(records) == 25


def test_job_never_reuses_an_existing_folder(staging):
    taken = staging / datetime.now().strftime("%Y-%m-%d-%H-%M-%S")
    taken.mkdir()
    job = _wait_for(generation_jobs.start_generation(_request(record_count=5))["job_id"])
    assert job["status"] == "completed", job["error"]
    assert job["batch_name"] != taken.name
    assert Path(job["folder"]).is_dir()


def test_unknown_job_is_none():
    assert generation_jobs.get_job("does-not-exist") is None


# ---------------------------------------------------------------------------
# Router, mounted on a fresh app
# ---------------------------------------------------------------------------

@pytest.fixture
def client(staging):
    app = FastAPI()
    app.include_router(v2_generation.router)
    return TestClient(app)


def test_router_criteria_options(client):
    response = client.get("/v2/generation/criteria-options")
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"owl_file", "groups", "limits"}
    assert body["groups"][0]["key"] == "departments"


def test_router_generate_flow(client):
    response = client.post("/v2/patients-data/generate", json=_request(record_count=12))
    assert response.status_code == 202
    job_id = response.json()["job_id"]

    job = _wait_for(job_id)
    assert job["status"] == "completed", job["error"]
    polled = client.get(f"/v2/patients-data/generate/jobs/{job_id}")
    assert polled.status_code == 200
    assert polled.json()["records_written"] == 12
    assert client.get("/v2/patients-data/generate/jobs/nope").status_code == 404


@pytest.mark.parametrize("body", [
    _request(record_count=0),
    _request(record_count=10000001),
    _request(departments=[]),
    _request(record_types=["NoSuchRecord"]),
])
def test_router_rejects_invalid_requests_with_400(client, body):
    response = client.post("/v2/patients-data/generate", json=body)
    assert response.status_code == 400
    assert response.json()["detail"]


def test_router_rejects_remote_location(client, monkeypatch):
    monkeypatch.setattr(patients_data, "load_location", lambda: "azure://container/staging")
    response = client.post("/v2/patients-data/generate", json=_request())
    assert response.status_code == 400
    assert response.json()["detail"] == (
        "Generation writes to local staging only in this version."
    )


def test_job_is_a_json_file_in_a_bucket(staging):
    snapshot = generation_jobs.start_generation(_request(record_count=3))
    job = _wait_for(snapshot["job_id"])
    assert job["status"] == "completed", job["error"]
    path = generation_jobs._job_path(snapshot["job_id"])
    assert path.is_file()
    assert path.parent.name == "bucket-000001"
    assert path.parent.parent == generation_jobs.jobs_root()


def test_buckets_roll_over_when_full(staging, monkeypatch):
    monkeypatch.setattr(generation_jobs, "JOBS_PER_BUCKET", 2)
    for _ in range(2):
        generation_jobs.start_generation(_request(record_count=1))
    for _ in range(50):
        if generation_jobs._current_bucket() == 2:
            break
        time.sleep(0.05)
    assert generation_jobs._current_bucket() == 2
    assert (generation_jobs.jobs_root() / "bucket-000002").is_dir()


def test_job_running_at_restart_is_reported_interrupted(staging):
    job_id = f"000001-{'a' * 32}"
    path = generation_jobs._bucket_dir(1)
    path.mkdir(parents=True, exist_ok=True)
    (path / f"{job_id}.json").write_text(json.dumps({
        "job_id": job_id, "status": "running", "record_count": 10,
        "records_written": 4, "files_written": 1, "batch_name": None,
        "folder": None, "criteria_file": None, "started_at": "2026-01-01T00:00:00+00:00",
        "finished_at": None, "error": None,
    }), encoding="utf-8")
    job = generation_jobs.get_job(job_id)
    assert job["status"] == "interrupted"
    assert "restarted" in job["error"]


def test_bad_job_ids_are_not_found(staging):
    assert generation_jobs.get_job("../../etc/passwd") is None
    assert generation_jobs.get_job("12-notvalid") is None
