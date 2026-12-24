"""Async patient data generation jobs (v2), persisted as JSON files.

Each job is one JSON file under ``<Patients_Data>/Generation_Jobs/bucket-NNNNNN/``.
A bucket holds at most ``JOBS_PER_BUCKET`` job files; when it is full the next
bucket is created. A job id starts with its bucket number, so a job is found
without an index. Jobs run in daemon threads in this process. A job that was
still queued or running when the API restarted is reported as ``interrupted``.
"""

from __future__ import annotations

import copy
import json
import os
import re
import threading
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from core.config import get_settings
from services import generation_criteria, patients_data
from services.patient_batch_generator import (
    BATCH_NAME_FORMAT,
    CRITERIA_FILE_NAME,
    generate_batch,
)

LOCAL_ONLY_MESSAGE = "Generation writes to local staging only in this version."
JOBS_PER_BUCKET = 10000
INTERRUPTED_MESSAGE = "The API restarted before this job finished."
SNAPSHOT_FIELDS = (
    "job_id", "status", "record_count", "records_written", "files_written",
    "batch_name", "folder", "criteria_file", "started_at", "finished_at", "error",
)
_JOB_ID_RE = re.compile(r"^(\d{6})-[0-9a-f]{32}$")
_BUCKET_RE = re.compile(r"^bucket-(\d{6})$")

# Overrides the configured jobs root (tests use this).
JOBS_ROOT: str | None = None

_LOCK = threading.Lock()
_ACTIVE: set[str] = set()
# Each job file is fixed when the job starts, so a finishing job never writes elsewhere.
_PATHS: dict[str, Path] = {}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def jobs_root() -> Path:
    if JOBS_ROOT:
        return Path(JOBS_ROOT)
    return Path(get_settings()["patients_generation_jobs_dir"])


def _bucket_dir(number: int) -> Path:
    return jobs_root() / f"bucket-{number:06d}"


def _current_bucket() -> int:
    """Number of the bucket that still has room, creating the next one when full."""
    root = jobs_root()
    root.mkdir(parents=True, exist_ok=True)
    numbers = sorted(
        int(m.group(1)) for entry in root.iterdir()
        if entry.is_dir() and (m := _BUCKET_RE.match(entry.name))
    )
    if not numbers:
        numbers = [1]
        _bucket_dir(1).mkdir(exist_ok=True)
    number = numbers[-1]
    used = sum(1 for f in _bucket_dir(number).iterdir() if f.suffix == ".json")
    if used >= JOBS_PER_BUCKET:
        number += 1
        _bucket_dir(number).mkdir(exist_ok=True)
    return number


def _job_path(job_id: str) -> Path | None:
    match = _JOB_ID_RE.match(job_id or "")
    if not match:
        return None
    return _bucket_dir(int(match.group(1))) / f"{job_id}.json"


def _write(path: Path, job: dict[str, Any]) -> None:
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(job, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def _snapshot(job: dict[str, Any]) -> dict[str, Any]:
    return {field: copy.deepcopy(job.get(field)) for field in SNAPSHOT_FIELDS}


def _path_for(job_id: str) -> Path | None:
    return _PATHS.get(job_id) or _job_path(job_id)


def _update(job_id: str, **fields: Any) -> None:
    path = _path_for(job_id)
    with _LOCK:
        job = json.loads(path.read_text(encoding="utf-8"))
        job.update(fields)
        _write(path, job)


def get_job(job_id: str) -> dict[str, Any] | None:
    path = _path_for(job_id)
    if path is None or not path.is_file():
        return None
    with _LOCK:
        job = json.loads(path.read_text(encoding="utf-8"))
        if job["status"] in ("queued", "running") and job_id not in _ACTIVE:
            job.update(status="interrupted", error=INTERRUPTED_MESSAGE, finished_at=_now_iso())
            _write(path, job)
    return _snapshot(job)


def local_staging_location() -> str:
    """The saved staging location, which must be a local folder in this version."""
    location = patients_data.load_location()
    if patients_data.storage_type_for(location) != "local":
        raise ValueError(LOCAL_ONLY_MESSAGE)
    return location


def _first_free_slot(base_dir: str, start: datetime) -> datetime:
    """First whole second at or after ``start`` whose batch folder does not exist."""
    slot = start.replace(microsecond=0)
    while os.path.exists(os.path.join(base_dir, slot.strftime(BATCH_NAME_FORMAT))):
        slot += timedelta(seconds=1)
    return slot


def _run_job(job_id: str, location: str, selection: dict[str, Any], requested_at: str, slot: datetime) -> None:
    _update(job_id, status="running")
    owl_file = generation_criteria.owl_path().name
    record_count = selection["record_count"]
    try:
        while True:
            name = slot.strftime(BATCH_NAME_FORMAT)
            criteria = generation_criteria.criteria_document(
                batch_name=name,
                requested_at=requested_at,
                record_count=record_count,
                owl_file=owl_file,
                selection=selection,
            )
            _update(
                job_id,
                batch_name=name,
                folder=os.path.join(location, name),
                criteria_file=os.path.join(location, name, CRITERIA_FILE_NAME),
            )
            try:
                result = generate_batch(
                    record_count,
                    location,
                    now=slot,
                    departments=selection["departments"],
                    treatments=selection["treatments"],
                    record_types=selection["record_types"],
                    lab_tests=selection["lab_tests"],
                    criteria_file=criteria,
                    on_file=lambda files, records: _update(
                        job_id, files_written=files, records_written=records,
                    ),
                )
                break
            except FileExistsError:
                # Another job created this folder after we chose it: take the next second.
                slot += timedelta(seconds=1)
        _update(
            job_id,
            status="completed",
            records_written=result["records"],
            files_written=len(result["files"]),
            finished_at=_now_iso(),
        )
    except Exception as exc:  # the job thread must never die silently
        _update(job_id, status="failed", error=f"{type(exc).__name__}: {exc}", finished_at=_now_iso())
    finally:
        with _LOCK:
            _ACTIVE.discard(job_id)


def start_generation(raw: dict[str, Any]) -> dict[str, Any]:
    """Validate a request, start a background job and return its first snapshot.

    Raises ``ValueError`` for an invalid request or a non-local staging location.
    """
    selection = generation_criteria.validate_selection(raw)
    location = local_staging_location()
    os.makedirs(location, exist_ok=True)

    with _LOCK:
        bucket = _current_bucket()
    job_id = f"{bucket:06d}-{uuid.uuid4().hex}"
    requested_at = datetime.now().astimezone().isoformat()
    slot = _first_free_slot(location, datetime.now())
    job = {
        "job_id": job_id,
        "status": "queued",
        "record_count": selection["record_count"],
        "records_written": 0,
        "files_written": 0,
        "batch_name": None,
        "folder": None,
        "criteria_file": None,
        "started_at": _now_iso(),
        "finished_at": None,
        "error": None,
        "requested_at": requested_at,
        "criteria": selection,
    }
    with _LOCK:
        path = _bucket_dir(bucket) / f"{job_id}.json"
        _write(path, job)
        _PATHS[job_id] = path
        _ACTIVE.add(job_id)
    thread = threading.Thread(
        target=_run_job,
        args=(job_id, location, selection, requested_at, slot),
        name=f"generation-{job_id[:8]}",
        daemon=True,
    )
    thread.start()
    return get_job(job_id) or _snapshot(job)
