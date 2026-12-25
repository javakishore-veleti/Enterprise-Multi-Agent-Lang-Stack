"""Populate jobs are kept in one JSON file per job, so a restart does not lose them (offline)."""

import importlib
import uuid
from datetime import datetime, timezone

import pytest

from services import patients_data as pd


@pytest.fixture
def jobs_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(pd, "_JOBS_DIR", tmp_path / "jobs")
    return tmp_path / "jobs"


def make_job(status="queued", items=("queued", "queued")):
    now = datetime.now(timezone.utc).isoformat()
    return {
        "job_id": uuid.uuid4().hex,
        "status": status,
        "location": "local",
        "created_at": now,
        "updated_at": now,
        "items": [{"folder": f"batch_{i}", "status": s, "message": None} for i, s in enumerate(items)],
    }


def test_job_is_written_to_its_own_file_and_read_back(jobs_dir):
    job = make_job()
    pd._write_job(job)
    assert (jobs_dir / f"{job['job_id']}.json").exists()
    assert pd.get_job(job["job_id"])["items"][0]["folder"] == "batch_0"


def test_job_survives_a_fresh_module_load(jobs_dir):
    job = make_job(status="completed", items=("ingested", "ingested"))
    pd._write_job(job)
    importlib.reload(pd)  # a new process has no memory of the old one
    pd._JOBS_DIR = jobs_dir
    got = pd.get_job(job["job_id"])
    assert got is not None and got["status"] == "completed"


def test_interrupted_job_is_marked_failed_and_finished_job_is_untouched(jobs_dir):
    running = make_job(status="running", items=("ingested", "running"))
    done = make_job(status="completed", items=("ingested", "ingested"))
    pd._write_job(running)
    pd._write_job(done)

    assert pd.mark_interrupted_jobs() == 1

    after = pd.get_job(running["job_id"])
    assert after["status"] == "failed"
    assert after["items"][0]["status"] == "ingested"
    assert after["items"][1]["status"] == "failed"
    assert after["items"][1]["message"] == pd.INTERRUPTED_MESSAGE
    assert pd.get_job(done["job_id"])["status"] == "completed"


def test_mark_interrupted_is_a_no_op_without_a_jobs_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(pd, "_JOBS_DIR", tmp_path / "missing")
    assert pd.mark_interrupted_jobs() == 0


def test_unsafe_job_ids_are_refused(jobs_dir):
    assert pd.get_job("../../etc/passwd") is None
    assert pd.get_job("not-a-job") is None
    assert pd.get_job("") is None


def test_update_job_applies_a_change_and_stamps_it(jobs_dir):
    job = make_job()
    pd._write_job(job)
    pd._set_item(job["job_id"], 0, status="ingested", message="Loaded 3 records")
    pd._finalize(job["job_id"])
    got = pd.get_job(job["job_id"])
    assert got["items"][0]["message"] == "Loaded 3 records"
    assert got["status"] == "completed_with_errors"
