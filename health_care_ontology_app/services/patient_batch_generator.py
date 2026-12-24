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
from typing import Any

BATCH_NAME_FORMAT = "%Y-%m-%d-%H-%M-%S"
MAX_RECORDS_PER_FILE = 10000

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


def _make_record(rng: random.Random, now: datetime, n: int) -> dict[str, Any]:
    dob_span = (_DOB_END - _DOB_START).days
    dob = _DOB_START + timedelta(days=rng.randint(0, dob_span))
    admitted = now.date() - timedelta(days=rng.randint(0, 730))
    code, name = rng.choice(DIAGNOSES)
    return {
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


def generate_batch(
    total_records: int,
    base_dir: str,
    *,
    now: datetime | None = None,
    seed: int | None = None,
    batch_size: int = MAX_RECORDS_PER_FILE,
) -> dict[str, Any]:
    """Write ``total_records`` synthetic patients into a new timestamped folder.

    Raises ``FileExistsError`` if the batch folder already exists.
    """
    if total_records < 1:
        raise ValueError("total_records must be >= 1")
    if not 1 <= batch_size <= MAX_RECORDS_PER_FILE:
        raise ValueError(f"batch_size must be between 1 and {MAX_RECORDS_PER_FILE}")

    now = now or datetime.now()
    name = now.strftime(BATCH_NAME_FORMAT)
    folder = os.path.join(base_dir, name)

    os.makedirs(base_dir, exist_ok=True)
    os.makedirs(folder, exist_ok=False)  # raises FileExistsError on reuse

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
                record = _make_record(rng, now, written + i + 1)
                fh.write(json.dumps(record, separators=(",", ":")) + "\n")
        files.append({"file": file_name, "records": count})
        written += count

    return {
        "folder": folder,
        "name": name,
        "records": written,
        "files": files,
    }
