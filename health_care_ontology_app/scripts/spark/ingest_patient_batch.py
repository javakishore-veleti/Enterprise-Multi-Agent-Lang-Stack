"""PySpark job: load one patient batch folder (JSON Lines) into Neo4j.

Run as:
    spark-submit scripts/spark/ingest_patient_batch.py --batch-path <folder-or-URI>

Reads NEO4J_URI, NEO4J_USERNAME, NEO4J_PASSWORD and NEO4J_DATABASE from the
environment. The job is idempotent (MERGE) and does not move the folder; the
orchestrator archives it after a zero exit code.
"""

from __future__ import annotations

import argparse
import os
import sys
from typing import Any, Callable, Iterable

APP_NAME = "ingest-patient-batch"
WRITE_BATCH_SIZE = 1000
FIELDS = [
    "patient_id", "first_name", "last_name", "date_of_birth", "gender",
    "branch_code", "diagnosis_code", "diagnosis_name", "admitted_on",
    "department", "treatment", "record_type",
]
# Generated (v2) selection fields. Batches written before they existed lack
# these columns, so they are filled with null when missing.
SELECTION_FIELDS = ("department", "treatment", "record_type")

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


def _to_dict(row: Any) -> dict[str, Any]:
    return row.asDict() if hasattr(row, "asDict") else dict(row)


def write_partition(
    rows: Iterable[Any],
    *,
    uri: str,
    username: str,
    password: str,
    database: str,
    batch_size: int = WRITE_BATCH_SIZE,
    driver_factory: Callable[..., Any] | None = None,
) -> int:
    """Write one Spark partition to Neo4j, one transaction per batch. Returns rows written."""
    if driver_factory is None:
        from neo4j import GraphDatabase

        driver_factory = GraphDatabase.driver

    driver = driver_factory(uri, auth=(username, password))
    written = 0
    try:
        batch: list[dict[str, Any]] = []
        for row in rows:
            batch.append(_to_dict(row))
            if len(batch) >= batch_size:
                written += _run_batch(driver, database, batch)
                batch = []
        if batch:
            written += _run_batch(driver, database, batch)
    finally:
        driver.close()
    return written


def _run_batch(driver: Any, database: str, batch: list[dict[str, Any]]) -> int:
    with driver.session(database=database) as session:
        with session.begin_transaction() as tx:
            tx.run(INGEST_CYPHER, rows=batch)
    return len(batch)


def _foreach_partition(rows: Iterable[Any], *, uri: str, username: str, password: str, database: str) -> None:
    write_partition(rows, uri=uri, username=username, password=password, database=database)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Ingest one patient batch folder into Neo4j.")
    parser.add_argument("--batch-path", required=True, help="Batch folder or URI (local, s3://, abfss://, ...).")
    args = parser.parse_args(argv)

    uri = os.environ.get("NEO4J_URI", "bolt://localhost:7687")
    username = os.environ.get("NEO4J_USERNAME", "neo4j")
    password = os.environ.get("NEO4J_PASSWORD", "")
    database = os.environ.get("NEO4J_DATABASE", "neo4j")

    from functools import partial

    from pyspark.sql import SparkSession
    from pyspark.sql.functions import lit

    spark = SparkSession.builder.appName(APP_NAME).getOrCreate()
    try:
        df = spark.read.json(args.batch_path)
        for column in SELECTION_FIELDS:
            if column not in df.columns:
                df = df.withColumn(column, lit(None).cast("string"))
        df = df.select(*FIELDS)
        count = df.count()
        df.foreachPartition(
            partial(_foreach_partition, uri=uri, username=username, password=password, database=database)
        )
        print(f"INGESTED {count} records from {args.batch_path}")
    finally:
        spark.stop()
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:  # noqa: BLE001 - report any failure and exit non-zero
        print(f"ingest failed: {exc}", file=sys.stderr)
        sys.exit(1)
