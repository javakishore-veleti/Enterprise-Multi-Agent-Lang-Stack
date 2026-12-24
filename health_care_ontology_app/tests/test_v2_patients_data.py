import json
import re
import subprocess
import time
from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import api
from core import auth
from services import patient_schema, patients_data


STAGING_NAME = "2026-01-15-10-00-00"
OTHER_NAME = "2026-02-20-09-30-00"


@pytest.fixture
def env(tmp_path, monkeypatch):
    """Point settings at tmp dirs and disable the API key gate."""
    staging = tmp_path / "staging"
    archive = tmp_path / "archive"
    staging.mkdir()
    archive.mkdir()
    settings = {
        "patients_default_staging_dir": str(staging),
        "patients_archive_dir": str(archive),
        "patients_settings_path": str(tmp_path / "patients_data_settings.json"),
        "spark_submit_bin": "spark-submit",
        "project_root": str(tmp_path),
        "neo4j_uri": "bolt://fake:7687",
        "neo4j_username": "neo4j",
        "neo4j_password": "",
        "neo4j_database": "neo4j",
        "api_key": "",
    }
    monkeypatch.setattr(patients_data, "get_settings", lambda: settings)
    monkeypatch.setattr(patient_schema, "get_settings", lambda: settings)
    monkeypatch.setattr(auth, "get_settings", lambda: settings)
    return settings


def make_batch(root: Path, name: str, files: int = 2, size: int = 10) -> Path:
    folder = root / name
    folder.mkdir(parents=True)
    for i in range(files):
        (folder / f"part-{i}.jsonl").write_text("x" * size, encoding="utf-8")
    return folder


# ---------------------------------------------------------------------------
# Names and locations
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("name", [STAGING_NAME, "2024-12-31-23-59-59"])
def test_valid_batch_names(name):
    assert patients_data.is_valid_batch_name(name)
    assert patients_data.parse_batch_name(name).year == int(name[:4])


@pytest.mark.parametrize("name", [
    "2026-1-15-10-00-00",
    "2026-02-30-10-00-00",   # impossible date
    "2026-01-15-10-00",      # too short
    "2026-01-15T10-00-00",
    "batch-2026-01-15",
    "",
])
def test_invalid_batch_names(name):
    assert not patients_data.is_valid_batch_name(name)
    with pytest.raises(ValueError):
        patients_data.parse_batch_name(name)


def test_normalize_local_location(tmp_path):
    assert patients_data.normalize_location(str(tmp_path) + "/") == str(tmp_path)
    assert patients_data.normalize_location("~/data").endswith("/data")
    assert not patients_data.normalize_location("~/data").startswith("~")


@pytest.mark.parametrize("raw", ["", "   ", None, "relative/path", "ftp://host/x", "s3://"])
def test_reject_bad_locations(raw):
    with pytest.raises(ValueError):
        patients_data.normalize_location(raw)


def test_normalize_remote_locations():
    assert patients_data.normalize_location("s3://my-bucket/some/prefix/") == "s3://my-bucket/some/prefix"
    assert patients_data.normalize_location("s3://my-bucket") == "s3://my-bucket"
    assert patients_data.normalize_location("azure://cont/a/b") == "azure://cont/a/b"


def test_storage_type_and_archive_locations(env):
    assert patients_data.storage_type_for("/abs/x") == "local"
    assert patients_data.storage_type_for("s3://b/p") == "s3"
    assert patients_data.storage_type_for("azure://c/p") == "azure_blob"
    assert patients_data.archive_location_for("/abs/x") == env["patients_archive_dir"]
    assert patients_data.archive_location_for("s3://bkt/stage") == (
        "s3://bkt/Archived/Raw/PatientsData/Neo4j-Ingest"
    )
    assert patients_data.archive_location_for("azure://cont/stage") == (
        "azure://cont/Archived/Raw/PatientsData/Neo4j-Ingest"
    )


# ---------------------------------------------------------------------------
# Settings persistence
# ---------------------------------------------------------------------------

def test_settings_default_then_save_and_load(env, tmp_path):
    assert patients_data.load_location() == env["patients_default_staging_dir"]

    override = str(tmp_path / "custom")
    record = patients_data.save_location(override)
    assert record["location"] == override
    assert record["updated_at"]

    saved = json.loads((tmp_path / "patients_data_settings.json").read_text())
    assert saved["location"] == override
    assert patients_data.load_location() == override


def test_settings_save_rejects_invalid(env, tmp_path):
    with pytest.raises(ValueError):
        patients_data.save_location("relative")
    assert not (tmp_path / "patients_data_settings.json").exists()


# ---------------------------------------------------------------------------
# Local storage listing and archive
# ---------------------------------------------------------------------------

def test_local_store_lists_only_valid_batches(tmp_path):
    make_batch(tmp_path, STAGING_NAME, files=2, size=10)
    (tmp_path / "not-a-batch").mkdir()
    (tmp_path / "2026-01-15-10-00-01").mkdir()
    (tmp_path / "2026-01-15-10-00-01" / "readme.txt").write_text("skip me")
    (tmp_path / "loose.jsonl").write_text("x")

    items = patients_data.LocalBatchStore(str(tmp_path)).list_batches()
    assert items == [
        {"name": STAGING_NAME, "file_count": 2, "total_bytes": 20},
        {"name": "2026-01-15-10-00-01", "file_count": 0, "total_bytes": 0},
    ]


def test_list_batches_status_and_date_filters(env):
    staging = Path(env["patients_default_staging_dir"])
    archive = Path(env["patients_archive_dir"])
    make_batch(staging, STAGING_NAME)
    make_batch(staging, OTHER_NAME)
    make_batch(archive, "2025-12-01-00-00-00")

    pending = patients_data.list_batches(status="pending")
    assert {i["name"] for i in pending["items"]} == {STAGING_NAME, OTHER_NAME}
    assert all(i["status"] == "pending" for i in pending["items"])
    assert pending["count"] == 2
    item = pending["items"][0]
    assert item["created_at"].startswith("2026-")
    assert item["location"] == env["patients_default_staging_dir"]

    ingested = patients_data.list_batches(status="ingested")
    assert [i["name"] for i in ingested["items"]] == ["2025-12-01-00-00-00"]
    assert ingested["items"][0]["status"] == "ingested"
    assert ingested["items"][0]["location"] == env["patients_archive_dir"]

    everything = patients_data.list_batches(status="all")
    assert everything["count"] == 3


def test_list_batches_date_filter_is_inclusive(env):
    staging = Path(env["patients_default_staging_dir"])
    make_batch(staging, "2026-01-15-23-59-59")
    make_batch(staging, "2026-01-16-00-00-00")
    make_batch(staging, "2026-01-17-08-00-00")

    result = patients_data.list_batches(
        status="pending", date_from=date(2026, 1, 15), date_to=date(2026, 1, 16)
    )
    assert [i["name"] for i in result["items"]] == ["2026-01-16-00-00-00", "2026-01-15-23-59-59"]


def test_list_batches_rejects_bad_status_and_range(env):
    with pytest.raises(ValueError):
        patients_data.list_batches(status="weird")
    with pytest.raises(ValueError):
        patients_data.list_batches(date_from=date(2026, 2, 1), date_to=date(2026, 1, 1))


def test_local_move_batch_into_archive(tmp_path):
    staging = tmp_path / "staging"
    archive = tmp_path / "archive"
    make_batch(staging, STAGING_NAME)
    store = patients_data.LocalBatchStore(str(staging))

    assert store.spark_path(STAGING_NAME) == str(staging / STAGING_NAME)
    new_path = store.move_batch(STAGING_NAME, str(archive))

    assert new_path == str(archive / STAGING_NAME)
    assert (archive / STAGING_NAME / "part-0.jsonl").exists()
    assert not (staging / STAGING_NAME).exists()


def test_local_move_refuses_remote_destination(tmp_path):
    make_batch(tmp_path, STAGING_NAME)
    with pytest.raises(ValueError):
        patients_data.LocalBatchStore(str(tmp_path)).move_batch(STAGING_NAME, "s3://b/p")


# ---------------------------------------------------------------------------
# Neo4j schema service (fake driver)
# ---------------------------------------------------------------------------

class _Result:
    def __init__(self, rows=None):
        self._rows = rows or []

    def data(self):
        return list(self._rows)

    def single(self):
        return self._rows[0] if self._rows else None

    def consume(self):
        return None


class FakeNeo4jState:
    def __init__(self):
        self.constraints: set[str] = set()
        self.meta: dict[str, dict] = {}


class FakeSession:
    def __init__(self, state: FakeNeo4jState):
        self.state = state

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def run(self, query, **params):
        if query.startswith("SHOW CONSTRAINTS"):
            return _Result([{"name": n} for n in sorted(self.state.constraints)])
        if query.startswith("CREATE"):
            self.state.constraints.add(re.match(r"CREATE \w+ (\w+)", query).group(1))
            return _Result()
        if query.startswith("MERGE (m:SchemaMeta"):
            entry = self.state.meta.setdefault(params["name"], {"created_at": params["now"]})
            entry.update(updated_at=params["now"], version=1)
            return _Result()
        if query.startswith("MATCH (m:SchemaMeta"):
            entry = self.state.meta.get(params["name"])
            return _Result([{"version": entry["version"], "updated_at": entry["updated_at"]}] if entry else [])
        raise AssertionError(f"unexpected query: {query}")


class FakeDriver:
    def __init__(self, state):
        self.state = state
        self.closed = False

    def session(self, database=None):
        assert database == "neo4j"
        return FakeSession(self.state)

    def close(self):
        self.closed = True


@pytest.fixture
def fake_neo4j(monkeypatch):
    state = FakeNeo4jState()
    drivers = []

    def _make():
        driver = FakeDriver(state)
        drivers.append(driver)
        return driver

    monkeypatch.setattr(patient_schema, "_driver", _make)
    return state, drivers


def test_schema_status_then_upsert(env, fake_neo4j):
    state, drivers = fake_neo4j
    status = patient_schema.get_status("multi_million_patients")
    assert status["created"] is False
    assert status["version"] is None
    assert set(status["missing"]) >= {"patient_id_unique", "branch_code_unique"}

    upserted = patient_schema.upsert_schema("multi_million_patients")
    assert upserted["created"] is True
    assert upserted["version"] == 1
    assert upserted["schema_name"] == "multi_million_patient_schema"
    assert upserted["missing"] == []
    assert {"patient_id_unique", "branch_code_unique"} <= state.constraints
    assert all(d.closed for d in drivers)


def test_schema_partial_state_is_not_created(env, fake_neo4j):
    state, _ = fake_neo4j
    state.constraints.add("patient_id_unique")
    state.meta["multi_million_patient_schema"] = {"created_at": "x", "updated_at": "x", "version": 1}
    status = patient_schema.get_status("multi_million_patients")
    assert status["created"] is False
    assert status["missing"] == ["branch_code_unique"]


def test_embeddings_schema_key(env, fake_neo4j):
    status = patient_schema.upsert_schema("multi_million_ontology_embeddings")
    assert status["schema_name"] == "multi_million_ontology_embeddings"
    assert status["created"] is True


# ---------------------------------------------------------------------------
# Populate jobs
# ---------------------------------------------------------------------------

def _wait_for_job(job_id: str, timeout: float = 5.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        job = patients_data.get_job(job_id)
        if job and job["status"] not in ("queued", "running"):
            return job
        time.sleep(0.02)
    raise AssertionError("job did not finish")


def test_populate_job_success_moves_to_archive(env, monkeypatch):
    staging = Path(env["patients_default_staging_dir"])
    archive = Path(env["patients_archive_dir"])
    make_batch(staging, STAGING_NAME)
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append((cmd, kwargs))
        return subprocess.CompletedProcess(cmd, 0, stdout="log line\nIngested 20 records\n", stderr="")

    monkeypatch.setattr(patients_data.subprocess, "run", fake_run)
    import services.diagnosis_linker as linker
    monkeypatch.setattr(
        linker, "link_diagnoses_from_settings",
        lambda *a, **k: {"diagnoses": 6, "linked": 4, "skipped": 2, "min_score": 0.6},
    )
    snapshot = patients_data.start_populate_job([STAGING_NAME])
    assert snapshot["status"] in ("queued", "running", "completed")

    job = _wait_for_job(snapshot["job_id"])
    assert job["status"] == "completed"
    assert job["items"][0]["status"] == "ingested"
    assert job["items"][0]["message"] == "Ingested 20 records; linked 4 of 6 diagnoses"
    assert (archive / STAGING_NAME / "part-0.jsonl").exists()
    assert not (staging / STAGING_NAME).exists()

    cmd, kwargs = calls[0]
    assert cmd[0] == "spark-submit"
    assert cmd[1].endswith("scripts/spark/ingest_patient_batch.py")
    assert cmd[2:] == ["--batch-path", str(staging / STAGING_NAME)]
    assert kwargs["timeout"] == 3600


def test_populate_job_failure_keeps_batch_in_staging(env, monkeypatch):
    staging = Path(env["patients_default_staging_dir"])
    make_batch(staging, STAGING_NAME)

    def fake_run(cmd, **kwargs):
        return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="boom " * 400)

    monkeypatch.setattr(patients_data.subprocess, "run", fake_run)
    job = _wait_for_job(patients_data.start_populate_job([STAGING_NAME])["job_id"])
    assert job["status"] == "failed"
    assert job["items"][0]["status"] == "failed"
    assert len(job["items"][0]["message"]) <= 1000
    assert (staging / STAGING_NAME).exists()


def test_missing_spark_submit_marks_failed(env, monkeypatch):
    make_batch(Path(env["patients_default_staging_dir"]), STAGING_NAME)

    def fake_run(cmd, **kwargs):
        raise FileNotFoundError(cmd[0])

    monkeypatch.setattr(patients_data.subprocess, "run", fake_run)
    job = _wait_for_job(patients_data.start_populate_job([STAGING_NAME])["job_id"])
    assert job["status"] == "failed"
    assert "spark-submit not found" in job["items"][0]["message"]


def test_populate_rejects_non_pending_folders(env):
    make_batch(Path(env["patients_default_staging_dir"]), STAGING_NAME)
    with pytest.raises(ValueError) as exc:
        patients_data.start_populate_job([STAGING_NAME, OTHER_NAME])
    assert OTHER_NAME in str(exc.value)
    assert STAGING_NAME not in str(exc.value)


def test_unknown_job_id_returns_none():
    assert patients_data.get_job("does-not-exist") is None


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@pytest.fixture
def client(env, fake_neo4j):
    return TestClient(api.app)


def test_route_schema_status_and_upsert(client):
    r = client.get("/v2/neo4j/schemas/multi_million_patients/status")
    assert r.status_code == 200
    assert r.json()["created"] is False

    r = client.post("/v2/neo4j/schemas/multi_million_patients/upsert")
    assert r.status_code == 200
    assert r.json()["created"] is True
    assert set(r.json()) == {"schema_key", "schema_name", "created", "version", "updated_at", "missing"}


def test_route_unknown_schema_key_is_404(client):
    assert client.get("/v2/neo4j/schemas/nope/status").status_code == 404
    assert client.post("/v2/neo4j/schemas/nope/upsert").status_code == 404


def test_route_settings_get_and_put(client, env, tmp_path):
    r = client.get("/v2/patients-data/settings")
    assert r.json() == {"location": env["patients_default_staging_dir"], "storage_type": "local"}

    r = client.put("/v2/patients-data/settings", json={"location": "s3://bkt/stage"})
    assert r.status_code == 200
    assert r.json() == {"location": "s3://bkt/stage", "storage_type": "s3"}
    assert client.get("/v2/patients-data/settings").json()["storage_type"] == "s3"

    r = client.put("/v2/patients-data/settings", json={"location": "relative/dir"})
    assert r.status_code == 400

    r = client.put("/v2/patients-data/settings", json={"location": "azure://c/p"})
    assert r.json()["storage_type"] == "azure_blob"


def test_route_batches_filters_and_errors(client, env):
    staging = Path(env["patients_default_staging_dir"])
    make_batch(staging, STAGING_NAME)
    make_batch(staging, OTHER_NAME)

    r = client.get("/v2/patients-data/batches", params={"status": "pending"})
    body = r.json()
    assert r.status_code == 200
    assert body["count"] == 2
    assert set(body["items"][0]) == {"name", "created_at", "file_count", "total_bytes", "location", "status"}

    r = client.get("/v2/patients-data/batches", params={"date_from": "2026-02-01", "date_to": "2026-02-28"})
    assert [i["name"] for i in r.json()["items"]] == [OTHER_NAME]

    assert client.get("/v2/patients-data/batches", params={"date_from": "2026-13-01"}).status_code == 400
    assert client.get("/v2/patients-data/batches", params={"status": "bogus"}).status_code == 422
    r = client.get("/v2/patients-data/batches", params={"date_from": "2026-03-01", "date_to": "2026-01-01"})
    assert r.status_code == 400


def test_route_populate_accepts_and_rejects(client, env, monkeypatch):
    staging = Path(env["patients_default_staging_dir"])
    make_batch(staging, STAGING_NAME)

    monkeypatch.setattr(
        patients_data.subprocess, "run",
        lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, stdout="ok\n", stderr=""),
    )
    r = client.post("/v2/patients-data/populate", json={"folders": [STAGING_NAME]})
    assert r.status_code == 202
    job_id = r.json()["job_id"]

    deadline = time.time() + 5
    while time.time() < deadline:
        job = client.get(f"/v2/patients-data/populate/jobs/{job_id}").json()
        if job["status"] not in ("queued", "running"):
            break
        time.sleep(0.02)
    assert job["status"] == "completed"

    assert client.get("/v2/patients-data/populate/jobs/unknown").status_code == 404
    assert client.post("/v2/patients-data/populate", json={"folders": [OTHER_NAME]}).status_code == 400
    assert client.post("/v2/patients-data/populate", json={"folders": []}).status_code == 422
