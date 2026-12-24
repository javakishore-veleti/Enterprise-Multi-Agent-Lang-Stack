"""v2 patient batch generator (offline)."""

from __future__ import annotations

import json
import os
import re
from datetime import datetime

import pytest

from services.patient_batch_generator import (
    BATCH_NAME_FORMAT,
    MAX_RECORDS_PER_FILE,
    generate_batch,
)

REQUIRED_KEYS = {
    "patient_id", "first_name", "last_name", "date_of_birth", "gender",
    "branch_code", "diagnosis_code", "diagnosis_name", "admitted_on",
}
NOW = datetime(2026, 12, 24, 9, 30, 5)


def _read_lines(folder: str):
    records = []
    for fname in sorted(os.listdir(folder)):
        with open(os.path.join(folder, fname), encoding="utf-8") as fh:
            records.extend(json.loads(line) for line in fh)
    return records


@pytest.fixture
def batch(tmp_path):
    return generate_batch(25000, str(tmp_path), now=NOW, seed=7)


def test_file_split_counts(batch):
    assert [f["records"] for f in batch["files"]] == [10000, 10000, 5000]
    assert [f["file"] for f in batch["files"]] == [
        "patients-0001.jsonl", "patients-0002.jsonl", "patients-0003.jsonl",
    ]
    assert batch["records"] == 25000
    assert sorted(os.listdir(batch["folder"])) == [f["file"] for f in batch["files"]]
    assert MAX_RECORDS_PER_FILE == 10000


def test_folder_name_format(batch):
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}-\d{2}-\d{2}-\d{2}", batch["name"])
    assert datetime.strptime(batch["name"], BATCH_NAME_FORMAT) == NOW
    assert batch["name"] == "2026-12-24-09-30-05"


def test_same_timestamp_twice_raises(tmp_path):
    generate_batch(10, str(tmp_path), now=NOW, seed=1)
    with pytest.raises(FileExistsError):
        generate_batch(10, str(tmp_path), now=NOW, seed=1)


def test_records_valid_and_unique(batch):
    records = _read_lines(batch["folder"])
    assert len(records) == 25000
    for rec in records:
        assert REQUIRED_KEYS <= set(rec)
        assert rec["branch_code"] in {"BR-NORTH", "BR-SOUTH", "BR-EAST", "BR-WEST", "BR-CENTRAL"}
        assert rec["gender"] in {"F", "M", "U"}
        dob = datetime.strptime(rec["date_of_birth"], "%Y-%m-%d").date()
        assert 1940 <= dob.year <= 2020
        admitted = datetime.strptime(rec["admitted_on"], "%Y-%m-%d").date()
        assert 0 <= (NOW.date() - admitted).days <= 730
    assert len({r["patient_id"] for r in records}) == len(records)


def test_invalid_arguments(tmp_path):
    with pytest.raises(ValueError):
        generate_batch(0, str(tmp_path), now=NOW)
    with pytest.raises(ValueError):
        generate_batch(10, str(tmp_path), now=NOW, batch_size=10001)
