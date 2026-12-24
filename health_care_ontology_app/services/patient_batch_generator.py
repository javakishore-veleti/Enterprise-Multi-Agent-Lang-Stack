"""Generate synthetic patient batch folders as JSON Lines files (v2).

Layout produced under ``base_dir``::

    <base_dir>/YYYY-MM-DD-HH-MM-SS/patients-0001.jsonl
    <base_dir>/YYYY-MM-DD-HH-MM-SS/patients-0002.jsonl
    ...

Each file holds at most ``MAX_RECORDS_PER_FILE`` records. Only local files are
written; the PySpark job in ``scripts/spark/ingest_patient_batch.py`` loads them.
"""

from __future__ import annotations

import json
import os
import random
from datetime import datetime, timedelta
from typing import Any, Callable

BATCH_NAME_FORMAT = "%Y-%m-%d-%H-%M-%S"
MAX_RECORDS_PER_FILE = 10000
# Starts with an underscore on purpose: Spark's JSON reader ignores such files.
CRITERIA_FILE_NAME = "_generation_criteria.json"
SELECTION_FIELDS = ("department", "treatment", "record_type")

BRANCH_CODES = ["BR-NORTH", "BR-SOUTH", "BR-EAST", "BR-WEST", "BR-CENTRAL"]
GENDERS = ["F", "M", "U"]
DIAGNOSES = [
    ("I10", "Hypertension"),
    ("E11", "Type 2 diabetes mellitus"),
    ("J45", "Asthma"),
    ("M54.5", "Low back pain"),
    ("F32", "Depressive episode"),
    ("N39.0", "Urinary tract infection"),
]
FIRST_NAMES = [
    "Aarav", "Priya", "Liam", "Olivia", "Noah", "Emma", "Mateo", "Sofia",
    "Kenji", "Yuki", "Amara", "Kwame", "Lucas", "Ava", "Ravi", "Meera",
]
LAST_NAMES = [
    "Smith", "Patel", "Garcia", "Kim", "Nguyen", "Okafor", "Mueller", "Rossi",
    "Tanaka", "Singh", "Brown", "Lopez", "Khan", "Cohen", "Walker", "Ito",
]

_REQUIRED_KEYS = (
    "patient_id", "first_name", "last_name", "date_of_birth", "gender",
    "branch_code", "diagnosis_code", "diagnosis_name", "admitted_on",
)
_DOB_START = datetime(1940, 1, 1).date()
_DOB_END = datetime(2020, 12, 31).date()


def _make_record(
    rng: random.Random,
    now: datetime,
    n: int,
    pools: dict[str, list[str]] | None = None,
) -> dict[str, Any]:
    dob_span = (_DOB_END - _DOB_START).days
    dob = _DOB_START + timedelta(days=rng.randint(0, dob_span))
    admitted = now.date() - timedelta(days=rng.randint(0, 730))
    code, name = rng.choice(DIAGNOSES)
    record = {
        "patient_id": f"P{now:%Y%m%d%H%M%S}{n:08d}",
        "first_name": rng.choice(FIRST_NAMES),
        "last_name": rng.choice(LAST_NAMES),
        "date_of_birth": dob.isoformat(),
        "gender": rng.choice(GENDERS),
        "branch_code": rng.choice(BRANCH_CODES),
        "diagnosis_code": code,
        "diagnosis_name": name,
        "admitted_on": admitted.isoformat(),
    }
    if pools is not None:
        record["department"] = rng.choice(pools["department"])
        record["treatment"] = rng.choice(pools["treatment"])
        record["record_type"] = rng.choice(pools["record_type"])
    return record


def _selection_pools(
    departments: list[str] | None,
    treatments: list[str] | None,
    record_types: list[str] | None,
) -> dict[str, list[str]] | None:
    """Return the per-field pools, or None when no selection was given."""
    if departments is None and treatments is None and record_types is None:
        return None
    pools = {
        "department": list(departments or []),
        "treatment": list(treatments or []),
        "record_type": list(record_types or []),
    }
    for field, values in pools.items():
        if not values:
            raise ValueError(f"{field} selection must not be empty")
    return pools


def generate_batch(
    total_records: int,
    base_dir: str,
    *,
    now: datetime | None = None,
    seed: int | None = None,
    batch_size: int = MAX_RECORDS_PER_FILE,
    departments: list[str] | None = None,
    treatments: list[str] | None = None,
    record_types: list[str] | None = None,
    lab_tests: list[str] | None = None,
    criteria_file: dict[str, Any] | None = None,
    on_file: Callable[[int, int], None] | None = None,
) -> dict[str, Any]:
    """Write ``total_records`` synthetic patients into a new timestamped folder.

    When ``departments``, ``treatments`` or ``record_types`` is given, every
    record gets a ``department``, ``treatment`` and ``record_type`` chosen at
    random from those lists (each must then be non-empty). ``lab_tests`` is
    accepted for the criteria record only; it does not add record fields.

    ``criteria_file`` (if given) is written once as ``CRITERIA_FILE_NAME`` in the
    batch folder before any patient file. ``on_file(files_written,
    records_written)`` runs after each patient file.

    Raises ``FileExistsError`` if the batch folder already exists.
    """
    if total_records < 1:
        raise ValueError("total_records must be >= 1")
    if not 1 <= batch_size <= MAX_RECORDS_PER_FILE:
        raise ValueError(f"batch_size must be between 1 and {MAX_RECORDS_PER_FILE}")
    pools = _selection_pools(departments, treatments, record_types)

    now = now or datetime.now()
    name = now.strftime(BATCH_NAME_FORMAT)
    folder = os.path.join(base_dir, name)

    os.makedirs(base_dir, exist_ok=True)
    os.makedirs(folder, exist_ok=False)  # raises FileExistsError on reuse

    if criteria_file is not None:
        with open(os.path.join(folder, CRITERIA_FILE_NAME), "w", encoding="utf-8") as fh:
            json.dump(criteria_file, fh, indent=2)

    rng = random.Random(seed)
    files: list[dict[str, Any]] = []
    written = 0
    file_index = 0
    while written < total_records:
        file_index += 1
        count = min(batch_size, total_records - written)
        file_name = f"patients-{file_index:04d}.jsonl"
        with open(os.path.join(folder, file_name), "w", encoding="utf-8") as fh:
            for i in range(count):
                record = _make_record(rng, now, written + i + 1, pools)
                fh.write(json.dumps(record, separators=(",", ":")) + "\n")
        files.append({"file": file_name, "records": count})
        written += count
        if on_file is not None:
            on_file(len(files), written)

    return {
        "folder": folder,
        "name": name,
        "records": written,
        "files": files,
    }
