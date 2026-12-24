"""Patient batch loader (services/patient_loader.py), offline."""

from __future__ import annotations

from datetime import datetime

import pytest

from services import patient_loader
from services.patient_batch_generator import generate_batch

NOW = datetime(2026, 12, 24, 9, 30, 5)


@pytest.fixture
def batch(tmp_path):
    return generate_batch(25000, str(tmp_path), now=NOW, seed=7)


@pytest.fixture
def settings(monkeypatch):
    values = {
        "neo4j_uri": "bolt://x:7687",
        "neo4j_username": "u",
        "neo4j_password": "p",
        "neo4j_database": "db",
    }
    monkeypatch.setattr(patient_loader, "get_settings", lambda: values)
    return values


class FakeTx:
    def __init__(self, log):
        self.log = log

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def run(self, query, **params):
        self.log.append((query, list(params["rows"])))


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


def test_loader_batches_and_merges(batch, settings):
    driver = FakeDriver()
    seen = {}

    def factory(uri, auth):
        seen.update(uri=uri, auth=auth)
        return driver

    result = patient_loader.load_batch_folder(batch["folder"], driver_factory=factory)

    assert result == {"records": 25000, "skipped": 0, "files": 3}
    assert seen == {"uri": "bolt://x:7687", "auth": ("u", "p")}
    assert driver.closed is True
    assert driver.session_db == "db"
    assert len(driver.log) == 25
    assert all(q == patient_loader.INGEST_CYPHER for q, _ in driver.log)
    assert [len(rows) for _, rows in driver.log] == [1000] * 25
    assert "MERGE (p:Patient {patient_id: r.patient_id})" in patient_loader.INGEST_CYPHER
    assert "UNWIND $rows AS r" in patient_loader.INGEST_CYPHER


def test_writer_closes_driver_on_error(settings):
    class Boom(FakeDriver):
        def session(self, database=None):
            raise RuntimeError("down")

    driver = Boom()
    with pytest.raises(RuntimeError):
        patient_loader.write_rows(
            [{"patient_id": "P1"}], uri="u", username="a", password="b", database="d",
            driver_factory=lambda uri, auth: driver,
        )
    assert driver.closed is True


def test_loader_skips_rows_without_patient_id_and_ignores_hidden_files(tmp_path, settings):
    folder = tmp_path / "2026-12-24-09-30-05"
    folder.mkdir()
    (folder / "patients-0001.jsonl").write_text(
        '{"patient_id": "P1", "branch_code": "BR-NORTH", "diagnosis_code": "D1"}\n'
        '{"first_name": "no id"}\n'
        "\n"
        '{"patient_id": "P2", "branch_code": "BR-SOUTH", "diagnosis_code": "D2"}\n',
        encoding="utf-8",
    )
    (folder / "_generation_criteria.json").write_text('{"patient_id": "NOT-LOADED"}', encoding="utf-8")
    (folder / ".hidden.jsonl").write_text('{"patient_id": "NOT-LOADED"}\n', encoding="utf-8")
    driver = FakeDriver()

    result = patient_loader.load_batch_folder(str(folder), driver_factory=lambda uri, auth: driver)

    assert result == {"records": 2, "skipped": 1, "files": 1}
    rows = driver.log[0][1]
    assert [r["patient_id"] for r in rows] == ["P1", "P2"]
    # Absent optional fields are passed as null.
    assert rows[0]["department"] is None
    assert rows[0]["record_type"] is None


def test_loader_rejects_remote_locations(settings):
    for path in ("s3://bucket/prefix/2026-12-24-09-30-05", "azure://container/x"):
        with pytest.raises(ValueError) as exc:
            patient_loader.load_batch_folder(path)
        assert str(exc.value) == "Loading from S3 or Azure is not available in this version."


def test_loader_missing_folder_raises(tmp_path, settings):
    with pytest.raises(FileNotFoundError):
        patient_loader.load_batch_folder(str(tmp_path / "nope"))


def test_loader_rejects_bad_batch_size(batch, settings):
    with pytest.raises(ValueError):
        patient_loader.load_batch_folder(batch["folder"], batch_size=0, driver_factory=lambda u, auth: FakeDriver())
