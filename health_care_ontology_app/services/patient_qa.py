"""Answer fixed questions about one patient from Neo4j.

Each question has one read-only Cypher template. The patient ID is the only
parameter, so an answer can only come from that patient's own records. Answer
text is built from the returned rows, not written by a model.
"""

from __future__ import annotations

from typing import Any, Callable, Literal

QuestionId = Literal["summary", "diagnoses", "treatment"]

QUESTIONS: dict[str, dict[str, str]] = {
    "summary": {
        "label": "Summarise this patient",
        "cypher": """
MATCH (p:Patient {patient_id: $patient_id})
OPTIONAL MATCH (p)-[:AT_BRANCH]->(b:Branch)
OPTIONAL MATCH (p)-[:HAS_DIAGNOSIS]->(d:Diagnosis)
RETURN p.first_name AS first_name, p.last_name AS last_name, p.gender AS gender,
       p.date_of_birth AS date_of_birth, b.branch_code AS branch_code,
       p.admitted_on AS admitted_on, count(DISTINCT d) AS diagnosis_count
""",
    },
    "diagnoses": {
        "label": "List diagnoses",
        "cypher": """
MATCH (p:Patient {patient_id: $patient_id})-[:HAS_DIAGNOSIS]->(d:Diagnosis)
RETURN d.code AS code, d.name AS name
ORDER BY name
LIMIT 50
""",
    },
    "treatment": {
        "label": "What treatment was recorded?",
        "cypher": """
MATCH (p:Patient {patient_id: $patient_id})
RETURN p.treatment AS treatment, p.department AS department,
       p.record_type AS record_type, p.admitted_on AS admitted_on
""",
    },
}

Runner = Callable[[str, dict], list[dict]]


def _text_summary(rows: list[dict]) -> str:
    if not rows:
        return "No record was found for this patient."
    r = rows[0]
    name = " ".join(x for x in (r.get("first_name"), r.get("last_name")) if x) or "This patient"
    parts = [f"{name}"]
    if r.get("gender"):
        parts.append(f"gender {r['gender']}")
    if r.get("date_of_birth"):
        parts.append(f"born {r['date_of_birth']}")
    if r.get("branch_code"):
        parts.append(f"at branch {r['branch_code']}")
    if r.get("admitted_on"):
        parts.append(f"admitted on {r['admitted_on']}")
    count = r.get("diagnosis_count") or 0
    parts.append(f"{count} diagnos{'is' if count == 1 else 'es'} recorded")
    return ", ".join(parts) + "."


def _text_diagnoses(rows: list[dict]) -> str:
    if not rows:
        return "No diagnoses are recorded for this patient."
    items = [f"{r.get('name') or 'Unnamed'}" + (f" ({r['code']})" if r.get("code") else "") for r in rows]
    return f"{len(rows)} diagnos{'is' if len(rows) == 1 else 'es'}: " + "; ".join(items) + "."


def _text_treatment(rows: list[dict]) -> str:
    if not rows or not rows[0].get("treatment"):
        return "No treatment is recorded for this patient."
    r = rows[0]
    text = f"Treatment: {r['treatment']}"
    if r.get("department"):
        text += f" in {r['department']}"
    if r.get("record_type"):
        text += f" (record type {r['record_type']}"
        text += f", admitted on {r['admitted_on']})" if r.get("admitted_on") else ")"
    return text + "."


BUILDERS = {"summary": _text_summary, "diagnoses": _text_diagnoses, "treatment": _text_treatment}


def answer_question(
    patient_id: str,
    question_id: str,
    *,
    session_runner: Runner | None = None,
    driver_factory: Callable[..., Any] | None = None,
) -> dict:
    """Run the fixed query for ``question_id`` and build the answer from its rows."""
    if question_id not in QUESTIONS:
        raise ValueError(f"Unknown question: {question_id}")
    question = QUESTIONS[question_id]
    params = {"patient_id": patient_id.strip()}

    if session_runner is None:
        from core.config import get_settings

        settings = get_settings()
        if driver_factory is None:
            from neo4j import GraphDatabase
            driver_factory = GraphDatabase.driver
        driver = driver_factory(
            settings["neo4j_uri"], auth=(settings["neo4j_username"], settings["neo4j_password"])
        )
        try:
            with driver.session(database=settings["neo4j_database"]) as session:
                rows = [dict(r) for r in session.run(question["cypher"], **params)]
        finally:
            driver.close()
    else:
        rows = session_runner(question["cypher"], params)

    if question_id == "summary" and rows and rows[0].get("first_name") is None and rows[0].get("gender") is None:
        rows = []  # no Patient node matched
    return {
        "question_id": question_id,
        "question": question["label"],
        "answer": BUILDERS[question_id](rows),
        "rows": rows,
        "cypher": " ".join(question["cypher"].split()),
    }
