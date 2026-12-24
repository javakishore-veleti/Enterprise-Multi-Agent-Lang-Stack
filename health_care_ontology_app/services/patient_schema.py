"""Generic registry of Neo4j schemas (constraints and indexes) for v2 patient data.

Each schema is identified by a schema_key. A schema counts as created when its
meta node (:SchemaMeta {name}) exists and every required constraint is present.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from neo4j import GraphDatabase

from core.config import get_settings

META_LABEL = "SchemaMeta"

SCHEMAS: dict[str, dict[str, Any]] = {
    "multi_million_patients": {
        "schema_name": "multi_million_patient_schema",
        "statements": [
            "CREATE CONSTRAINT patient_id_unique IF NOT EXISTS "
            "FOR (p:Patient) REQUIRE p.patient_id IS UNIQUE",
            "CREATE CONSTRAINT branch_code_unique IF NOT EXISTS "
            "FOR (b:Branch) REQUIRE b.branch_code IS UNIQUE",
            "CREATE INDEX patient_branch_code_idx IF NOT EXISTS "
            "FOR (p:Patient) ON (p.branch_code)",
        ],
        "required_constraints": ["patient_id_unique", "branch_code_unique"],
    },
    "multi_million_ontology_embeddings": {
        "schema_name": "multi_million_ontology_embeddings",
        "statements": [
            "CREATE CONSTRAINT multi_million_ontology_concept_name_unique IF NOT EXISTS "
            "FOR (c:MultiMillionOntologyConcept) REQUIRE c.name IS UNIQUE",
        ],
        "required_constraints": ["multi_million_ontology_concept_name_unique"],
    },
}


def is_known_schema(schema_key: str) -> bool:
    return schema_key in SCHEMAS


def _definition(schema_key: str) -> dict[str, Any]:
    if schema_key not in SCHEMAS:
        raise ValueError(f"Unknown schema_key: {schema_key}")
    return SCHEMAS[schema_key]


def _driver():
    settings = get_settings()
    return GraphDatabase.driver(
        settings["neo4j_uri"],
        auth=(settings["neo4j_username"], settings["neo4j_password"]),
    )


def _status_with_session(session, schema_key: str) -> dict:
    definition = _definition(schema_key)
    constraint_names = {
        row["name"] for row in session.run("SHOW CONSTRAINTS YIELD name RETURN name").data()
    }
    meta = session.run(
        f"MATCH (m:{META_LABEL} {{name: $name}}) "
        "RETURN m.version AS version, m.updated_at AS updated_at",
        name=definition["schema_name"],
    ).single()

    missing = [c for c in definition["required_constraints"] if c not in constraint_names]
    constraints_ok = not missing
    if meta is None:
        missing.append(f"{META_LABEL}:{definition['schema_name']}")
    return {
        "schema_key": schema_key,
        "schema_name": definition["schema_name"],
        "created": meta is not None and constraints_ok,
        "version": meta["version"] if meta is not None else None,
        "updated_at": meta["updated_at"] if meta is not None else None,
        "missing": missing,
    }


def get_status(schema_key: str) -> dict:
    _definition(schema_key)
    driver = _driver()
    try:
        with driver.session(database=get_settings()["neo4j_database"]) as session:
            return _status_with_session(session, schema_key)
    finally:
        driver.close()


def upsert_schema(schema_key: str) -> dict:
    """Run every statement (idempotent), record the meta node, return status."""
    definition = _definition(schema_key)
    now = datetime.now(timezone.utc).isoformat()
    driver = _driver()
    try:
        with driver.session(database=get_settings()["neo4j_database"]) as session:
            for statement in definition["statements"]:
                session.run(statement).consume()
            session.run(
                f"MERGE (m:{META_LABEL} {{name: $name}}) "
                "ON CREATE SET m.created_at = $now "
                "SET m.updated_at = $now, m.version = 1",
                name=definition["schema_name"],
                now=now,
            ).consume()
            return _status_with_session(session, schema_key)
    finally:
        driver.close()
