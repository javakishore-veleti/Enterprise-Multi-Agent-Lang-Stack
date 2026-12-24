"""Search Patient nodes in Neo4j (multi-million patients).

Criteria are optional. Values are passed as Cypher parameters, never built
into the query text. At most ``MAX_ROWS`` rows come back; one extra row is
fetched so the caller can tell that the result was cut short.
"""

from __future__ import annotations

from typing import Any, Callable

MAX_ROWS = 1000

CRITERIA_FIELDS = ("patient_id", "name", "branch_code", "gender", "department", "treatment", "diagnosis")

SEARCH_CYPHER = """
MATCH (p:Patient)
OPTIONAL MATCH (p)-[:HAS_DIAGNOSIS]->(d:Diagnosis)
WITH p, d
WHERE ($patient_id = '' OR toLower(p.patient_id) CONTAINS toLower($patient_id))
  AND ($name = '' OR toLower(coalesce(p.first_name, '') + ' ' + coalesce(p.last_name, '')) CONTAINS toLower($name))
  AND ($branch_code = '' OR toLower(coalesce(p.branch_code, '')) = toLower($branch_code))
  AND ($gender = '' OR toLower(coalesce(p.gender, '')) = toLower($gender))
  AND ($department = '' OR toLower(coalesce(p.department, '')) CONTAINS toLower($department))
  AND ($treatment = '' OR toLower(coalesce(p.treatment, '')) CONTAINS toLower($treatment))
  AND ($diagnosis = '' OR toLower(coalesce(d.code, '')) CONTAINS toLower($diagnosis)
       OR toLower(coalesce(d.name, '')) CONTAINS toLower($diagnosis))
RETURN p.patient_id AS patient_id, p.first_name AS first_name, p.last_name AS last_name,
       p.date_of_birth AS date_of_birth, p.gender AS gender, p.branch_code AS branch_code,
       p.admitted_on AS admitted_on, p.department AS department, p.treatment AS treatment,
       p.record_type AS record_type, d.code AS diagnosis_code, d.name AS diagnosis_name
ORDER BY patient_id
LIMIT $limit
"""

COLUMNS = (
    "patient_id", "first_name", "last_name", "date_of_birth", "gender", "branch_code",
    "admitted_on", "department", "treatment", "record_type", "diagnosis_code", "diagnosis_name",
)


def normalise_criteria(criteria: dict[str, Any]) -> dict[str, str]:
    return {key: str(criteria.get(key) or "").strip() for key in CRITERIA_FIELDS}


PATIENT_CYPHER = """
MATCH (p:Patient {patient_id: $patient_id})
OPTIONAL MATCH (p)-[:HAS_DIAGNOSIS]->(d:Diagnosis)
RETURN p.patient_id AS patient_id, p.first_name AS first_name, p.last_name AS last_name,
       p.date_of_birth AS date_of_birth, p.gender AS gender, p.branch_code AS branch_code,
       p.admitted_on AS admitted_on, p.department AS department, p.treatment AS treatment,
       p.record_type AS record_type,
       collect(DISTINCT {code: d.code, name: d.name}) AS diagnoses
"""


def get_patient(
    patient_id: str,
    *,
    driver_factory: Callable[..., Any] | None = None,
    session_runner: Callable[[str, dict], list[dict]] | None = None,
) -> dict | None:
    """Return one patient with their diagnoses, or None when the ID is unknown."""
    from core.config import get_settings

    params = {"patient_id": patient_id.strip()}
    if session_runner is None:
        settings = get_settings()
        if driver_factory is None:
            from neo4j import GraphDatabase
            driver_factory = GraphDatabase.driver
        driver = driver_factory(
            settings["neo4j_uri"], auth=(settings["neo4j_username"], settings["neo4j_password"])
        )
        try:
            with driver.session(database=settings["neo4j_database"]) as session:
                rows = [dict(r) for r in session.run(PATIENT_CYPHER, **params)]
        finally:
            driver.close()
    else:
        rows = session_runner(PATIENT_CYPHER, params)

    if not rows or rows[0].get("patient_id") is None:
        return None
    row = rows[0]
    row["diagnoses"] = [d for d in (row.get("diagnoses") or []) if d.get("code") or d.get("name")]
    return row


def search_patients(
    criteria: dict[str, Any],
    *,
    driver_factory: Callable[..., Any] | None = None,
    session_runner: Callable[[str, dict], list[dict]] | None = None,
) -> dict:
    """Run the search and return rows (max MAX_ROWS) plus a truncation flag."""
    from core.config import get_settings

    params = normalise_criteria(criteria)
    params["limit"] = MAX_ROWS + 1
    if session_runner is None:
        settings = get_settings()
        if driver_factory is None:
            from neo4j import GraphDatabase
            driver_factory = GraphDatabase.driver
        driver = driver_factory(
            settings["neo4j_uri"], auth=(settings["neo4j_username"], settings["neo4j_password"])
        )
        try:
            with driver.session(database=settings["neo4j_database"]) as session:
                rows = [dict(r) for r in session.run(SEARCH_CYPHER, **params)]
        finally:
            driver.close()
    else:
        rows = session_runner(SEARCH_CYPHER, params)

    truncated = len(rows) > MAX_ROWS
    rows = rows[:MAX_ROWS]
    return {"max_rows": MAX_ROWS, "returned": len(rows), "truncated": truncated, "items": rows}
