"""Async patient data generation jobs (v2).

A job writes ``_generation_criteria.json`` and then ``patients-NNNN.jsonl``
files into a new batch folder under the saved local staging location. Jobs run
in daemon threads and live in an in-process dict, so they are lost on restart.
"""

from __future__ import annotations

import copy
import os
import threading
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from services import generation_criteria, patients_data
from services.patient_batch_generator import (
    BATCH_NAME_FORMAT,
    CRITERIA_FILE_NAME,
    generate_batch,
)

LOCAL_ONLY_MESSAGE = "Generation writes to local staging only in this version."
SNAPSHOT_FIELDS = (
    "job_id", "status", "record_count", "records_written", "files_written",
    "batch_name", "folder", "criteria_file", "started_at", "finished_at", "error",
)

_JOBS: dict[str, dict[str, Any]] = {}
_JOBS_LOCK = threading.Lock()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _snapshot(job: dict[str, Any]) -> dict[str, Any]:
    return {field: copy.deepcopy(job[field]) for field in SNAPSHOT_FIELDS}


def get_job(job_id: str) -> dict[str, Any] | None:
    with _JOBS_LOCK:
        job = _JOBS.get(job_id)
        return _snapshot(job) if job else None


def _update(job_id: str, **fields: Any) -> None:
    with _JOBS_LOCK:
        _JOBS[job_id].update(fields)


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


def start_generation(raw: dict[str, Any]) -> dict[str, Any]:
    """Validate a request, start a background job and return its first snapshot.

    Raises ``ValueError`` for an invalid request or a non-local staging location.
    """
    selection = generation_criteria.validate_selection(raw)
    location = local_staging_location()
    os.makedirs(location, exist_ok=True)

    job_id = uuid.uuid4().hex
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
    }
    with _JOBS_LOCK:
        _JOBS[job_id] = job
    thread = threading.Thread(
        target=_run_job,
        args=(job_id, location, selection, requested_at, slot),
        name=f"generation-{job_id[:8]}",
        daemon=True,
    )
    thread.start()
    return get_job(job_id) or _snapshot(job)
