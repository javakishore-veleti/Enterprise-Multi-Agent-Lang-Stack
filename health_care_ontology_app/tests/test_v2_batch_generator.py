"""v2 patient batch generator, Spark ingest writer, and Airflow DAG (offline)."""

from __future__ import annotations

import ast
import importlib.util
import json
import os
import re
from datetime import datetime
from pathlib import Path

import pytest

from services.patient_batch_generator import (
    BATCH_NAME_FORMAT,
    MAX_RECORDS_PER_FILE,
    generate_batch,
)

APP_DIR = Path(__file__).resolve().parents[1]
REQUIRED_KEYS = {
    "patient_id", "first_name", "last_name", "date_of_birth", "gender",
    "branch_code", "diagnosis_code", "diagnosis_name", "admitted_on",
}
NOW = datetime(2026, 12, 24, 9, 30, 5)


def _load_module(rel_path: str, name: str):
    spec = importlib.util.spec_from_file_location(name, APP_DIR / rel_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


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


class FakeTx:
    def __init__(self, log):
        self.log = log

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def run(self, query, **params):
        self.log.append((query, len(params["rows"])))


class FakeSession:
    def __init__(self, log):
        self.log = log

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def begin_transaction(self):
        return FakeTx(self.log)


class FakeDriver:
    def __init__(self):
        self.log = []
        self.closed = False
        self.session_db = None

    def session(self, database=None):
        self.session_db = database
        return FakeSession(self.log)

    def close(self):
        self.closed = True


def test_ingest_writer_batches_and_merges(batch):
    ingest = _load_module("scripts/spark/ingest_patient_batch.py", "ingest_patient_batch")
    rows = _read_lines(batch["folder"])
    driver = FakeDriver()
    seen_auth = {}

    def factory(uri, auth):
        seen_auth.update(uri=uri, auth=auth)
        return driver

    written = ingest.write_partition(
        rows, uri="bolt://x:7687", username="u", password="p", database="db",
        driver_factory=factory,
    )

    assert written == 25000
    assert seen_auth == {"uri": "bolt://x:7687", "auth": ("u", "p")}
    assert driver.closed is True
    assert driver.session_db == "db"
    assert len(driver.log) == 25
    assert all(q == ingest.INGEST_CYPHER for q, _ in driver.log)
    assert [n for _, n in driver.log[:-1]] == [1000] * 24
    assert driver.log[-1][1] == 1000
    assert "MERGE (p:Patient {patient_id: r.patient_id})" in ingest.INGEST_CYPHER
    assert "UNWIND $rows AS r" in ingest.INGEST_CYPHER


def test_ingest_writer_closes_driver_on_error():
    ingest = _load_module("scripts/spark/ingest_patient_batch.py", "ingest_patient_batch_err")

    class Boom(FakeDriver):
        def session(self, database=None):
            raise RuntimeError("down")

    driver = Boom()
    with pytest.raises(RuntimeError):
        ingest.write_partition(
            [{"patient_id": "P1"}], uri="u", username="a", password="b", database="d",
            driver_factory=lambda uri, auth: driver,
        )
    assert driver.closed is True


def test_dag_parses_and_declares_task():
    source = (APP_DIR / "airflow" / "dags" / "patient_batch_generator_dag.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    literals = {n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)}
    assert "patient_batch_generator" in literals
    assert "generate_batch" in literals
    assert "{{ params.total_records }}" in source  # Jinja braces stay literal
