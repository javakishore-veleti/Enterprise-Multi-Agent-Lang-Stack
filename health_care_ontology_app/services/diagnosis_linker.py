"""Link patient Diagnosis nodes to multi-million ontology concepts.

Each distinct Diagnosis (by code) is embedded from its name, and the closest
MultiMillionOntologyConcept in the vector index becomes a MAPS_TO relationship
with the similarity score stored on it. Work is per distinct diagnosis code,
not per patient, so it stays small even for millions of patients.
"""

from __future__ import annotations

from typing import Callable, Iterable

from core.config import get_settings

VECTOR_INDEX = "multi_million_ontology_concept_embeddings"
DEFAULT_MIN_SCORE = 0.6

_FETCH_DIAGNOSES = """
MATCH (d:Diagnosis)
WHERE d.code IS NOT NULL AND d.name IS NOT NULL
RETURN d.code AS code, d.name AS name
ORDER BY code
"""

_NEAREST_CONCEPT = """
CALL db.index.vector.queryNodes($index, 1, $vector)
YIELD node, score
RETURN node.name AS concept, score
"""

_WRITE_LINK = """
MATCH (d:Diagnosis {code: $code})
MATCH (c:MultiMillionOntologyConcept {name: $concept})
MERGE (d)-[r:MAPS_TO]->(c)
SET r.score = $score
"""


def link_diagnoses(
    session,
    embed: Callable[[str], list[float]],
    *,
    min_score: float = DEFAULT_MIN_SCORE,
) -> dict:
    """Create MAPS_TO relationships for every diagnosis with a close enough concept."""
    rows = list(session.run(_FETCH_DIAGNOSES))
    linked = 0
    skipped = 0
    for row in rows:
        vector = embed(row["name"])
        nearest = session.run(_NEAREST_CONCEPT, index=VECTOR_INDEX, vector=vector).single()
        if nearest is None or nearest["score"] < min_score:
            skipped += 1
            continue
        session.run(
            _WRITE_LINK,
            code=row["code"],
            concept=nearest["concept"],
            score=float(nearest["score"]),
        ).consume()
        linked += 1
    return {"diagnoses": len(rows), "linked": linked, "skipped": skipped, "min_score": min_score}


def _ollama_embed(text: str) -> list[float]:
    import ollama

    response = ollama.embeddings(model=get_settings()["embedding_model"], prompt=text)
    return response["embedding"]


def link_diagnoses_from_settings(embed: Callable[[str], list[float]] | None = None) -> dict:
    """Open a driver from settings and run the linker."""
    from neo4j import GraphDatabase

    settings = get_settings()
    driver = GraphDatabase.driver(
        settings["neo4j_uri"],
        auth=(settings["neo4j_username"], settings["neo4j_password"]),
    )
    try:
        with driver.session(database=settings["neo4j_database"]) as session:
            return link_diagnoses(session, embed or _ollama_embed)
    finally:
        driver.close()
