"""Load one patient batch folder (JSON Lines) into Neo4j, in process.

Every ``*.jsonl`` file directly inside the folder is read line by line. Each
line is one patient record. Rows without a ``patient_id`` are skipped and
counted. Writes use MERGE, so loading the same folder twice is safe.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Callable, Iterable, Iterator

from core.config import get_settings

WRITE_BATCH_SIZE = 1000
FIELDS = (
    "patient_id", "first_name", "last_name", "date_of_birth", "gender",
    "branch_code", "diagnosis_code", "diagnosis_name", "admitted_on",
    "department", "treatment", "record_type",
)
REMOTE_UNAVAILABLE_MESSAGE = "Loading from S3 or Azure is not available in this version."

INGEST_CYPHER = """
UNWIND $rows AS r
MERGE (p:Patient {patient_id: r.patient_id})
SET p.first_name = r.first_name, p.last_name = r.last_name, p.date_of_birth = r.date_of_birth,
    p.gender = r.gender, p.branch_code = r.branch_code, p.admitted_on = r.admitted_on,
    p.department = r.department, p.treatment = r.treatment, p.record_type = r.record_type
MERGE (b:Branch {branch_code: r.branch_code})
MERGE (p)-[:AT_BRANCH]->(b)
MERGE (d:Diagnosis {code: r.diagnosis_code}) SET d.name = r.diagnosis_name
MERGE (p)-[:HAS_DIAGNOSIS]->(d)
"""


def _is_remote(path: str) -> bool:
    lowered = str(path).strip().lower()
    return lowered.startswith("s3://") or lowered.startswith("azure://") or "://" in lowered


def _batch_files(folder: Path) -> list[Path]:
    return sorted(
        f for f in folder.glob("*.jsonl")
        if f.is_file() and not f.name.startswith(("_", "."))
    )


def _iter_rows(files: Iterable[Path], counters: dict[str, int]) -> Iterator[dict[str, Any]]:
    """Yield normalized rows. Rows that are not objects or lack patient_id are counted as skipped."""
    for file in files:
        with file.open(encoding="utf-8") as fh:
            for line in fh:
                if not line.strip():
                    continue
                try:
                    raw = json.loads(line)
                except ValueError:
                    counters["skipped"] += 1
                    continue
                if not isinstance(raw, dict) or not raw.get("patient_id"):
                    counters["skipped"] += 1
                    continue
                # Optional fields missing from older batches become null.
                yield {key: raw.get(key) for key in FIELDS}


def _run_batch(driver: Any, database: str, batch: list[dict[str, Any]]) -> int:
    with driver.session(database=database) as session:
        with session.begin_transaction() as tx:
            tx.run(INGEST_CYPHER, rows=batch)
    return len(batch)


def write_rows(
    rows: Iterable[dict[str, Any]],
    *,
    uri: str,
    username: str,
    password: str,
    database: str,
    batch_size: int = WRITE_BATCH_SIZE,
    driver_factory: Callable[..., Any] | None = None,
) -> int:
    """Write rows to Neo4j, one transaction per batch. Returns rows written."""
    if batch_size < 1:
        raise ValueError("batch_size must be at least 1")
    if driver_factory is None:
        from neo4j import GraphDatabase

        driver_factory = GraphDatabase.driver

    driver = driver_factory(uri, auth=(username, password))
    written = 0
    try:
        batch: list[dict[str, Any]] = []
        for row in rows:
            batch.append(row)
            if len(batch) >= batch_size:
                written += _run_batch(driver, database, batch)
                batch = []
        if batch:
            written += _run_batch(driver, database, batch)
    finally:
        driver.close()
    return written


def load_batch_folder(
    path: str,
    batch_size: int = WRITE_BATCH_SIZE,
    driver_factory: Callable[..., Any] | None = None,
) -> dict:
    """Load every ``*.jsonl`` file in a local batch folder into Neo4j.

    Returns ``{"records": written, "skipped": skipped, "files": n}``. Connection
    errors propagate to the caller.
    """
    if _is_remote(path):
        raise ValueError(REMOTE_UNAVAILABLE_MESSAGE)
    folder = Path(os.path.expanduser(str(path)))
    if not folder.is_dir():
        raise FileNotFoundError(f"Batch folder not found: {folder}")

    settings = get_settings()
    files = _batch_files(folder)
    counters = {"skipped": 0}
    written = write_rows(
        _iter_rows(files, counters),
        uri=settings["neo4j_uri"],
        username=settings["neo4j_username"],
        password=settings["neo4j_password"],
        database=settings["neo4j_database"],
        batch_size=batch_size,
        driver_factory=driver_factory,
    )
    return {"records": written, "skipped": counters["skipped"], "files": len(files)}
