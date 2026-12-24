"""
v2 ontology embedding pipeline for the multi-million patient deployment.

Embeds the patient-free ontology copy (healthcare_ontology_multi_million.owl)
into Neo4j under its own label and vector index, so it never mixes with the
sample instance data written by services/embedding_service.py:

    (:MultiMillionOntologyConcept {name, embedding})
    vector index: multi_million_ontology_concept_embeddings (768 dims, cosine)

Concept-text extraction (extract_annotations), the Ollama call
(generate_embedding) and per-class processing (process_document) are
inherited from the existing EmbeddingService. Only the parts that touch
Neo4j labels and indexes, and the ontology loading, are overridden here.
The existing service and its label, index and behaviour are not changed.
"""

import logging
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

from neo4j import GraphDatabase
from owlready2 import World

from core.config import get_settings
from services.embedding_service import EmbeddingService

logger = logging.getLogger(__name__)

NODE_LABEL = "MultiMillionOntologyConcept"
VECTOR_INDEX_NAME = "multi_million_ontology_concept_embeddings"
VECTOR_DIMENSIONS = 768
VECTOR_SIMILARITY = "cosine"

# One sync at a time per process; concurrent requests wait for the lock.
_sync_lock = threading.Lock()


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _resolve_owl_path(path_value: str) -> Path:
    path = Path(path_value)
    if not path.is_absolute():
        path = Path(get_settings()["project_root"]) / path
    return path.resolve()


class OntologyEmbeddingSyncV2(EmbeddingService):
    """Embeds the multi-million ontology copy into the v2 label and index."""

    VECTOR_INDEX_NAME = VECTOR_INDEX_NAME
    VECTOR_DIMENSIONS = VECTOR_DIMENSIONS
    VECTOR_SIMILARITY = VECTOR_SIMILARITY

    def __init__(
        self,
        owl_path: Optional[str] = None,
        driver=None,
        database: Optional[str] = None,
        embedding_model: Optional[str] = None,
    ):
        # Deliberately does not call EmbeddingService.__init__: that loads the
        # ontology into owlready2's default world and creates a driver, and the
        # v2 copy must not share state with the sample-data service.
        settings = get_settings()

        self.owl_file = _resolve_owl_path(
            owl_path or settings["owl_multi_million_file"]
        )

        # Private World: the copy shares its IRI with the original ontology,
        # so loading both into the default world would collide.
        self.world = World()
        self.onto = self.world.get_ontology(str(self.owl_file)).load()

        self.embedding_model = embedding_model or settings["embedding_model"]
        self.database = database or settings["neo4j_database"]

        if driver is None:
            driver = GraphDatabase.driver(
                settings["neo4j_uri"],
                auth=(settings["neo4j_username"], settings["neo4j_password"]),
            )
        self.driver = driver

    # =================================================
    # NEO4J LABEL AND VECTOR INDEX (v2 names only)
    # =================================================

    def vector_index_exists(self) -> bool:
        query = """
        SHOW VECTOR INDEXES
        YIELD name
        WHERE name = $index_name
        RETURN count(*) AS count
        """
        with self.driver.session(database=self.database) as session:
            record = session.run(
                query, index_name=self.VECTOR_INDEX_NAME
            ).single()
            return record["count"] > 0

    def create_vector_index(self) -> None:
        query = f"""
        CREATE VECTOR INDEX {self.VECTOR_INDEX_NAME}
        IF NOT EXISTS
        FOR (n:{NODE_LABEL})
        ON (n.embedding)
        OPTIONS {{
            indexConfig: {{
                `vector.dimensions`: {self.VECTOR_DIMENSIONS},
                `vector.similarity_function`: '{self.VECTOR_SIMILARITY}'
            }}
        }}
        """
        with self.driver.session(database=self.database) as session:
            session.run(query)
        logger.info("Ensured vector index '%s'.", self.VECTOR_INDEX_NAME)

    def store_embedding(self, node_name: str, embedding: List[float]) -> None:
        with self.driver.session(database=self.database) as session:
            session.run(
                f"""
                MERGE (n:{NODE_LABEL} {{name: $name}})
                SET n.embedding = $embedding
                """,
                name=node_name,
                embedding=embedding,
            )

    def get_embedded_node_names(self) -> set:
        names = set()
        with self.driver.session(database=self.database) as session:
            rows = session.run(
                f"""
                MATCH (n:{NODE_LABEL})
                WHERE n.embedding IS NOT NULL
                RETURN n.name AS name
                """
            )
            for record in rows:
                if record.get("name"):
                    names.add(record["name"])
        return names

    def count_embedded_nodes(self) -> int:
        with self.driver.session(database=self.database) as session:
            record = session.run(
                f"""
                MATCH (n:{NODE_LABEL})
                WHERE n.embedding IS NOT NULL
                RETURN count(n) AS count
                """
            ).single()
        return int(record["count"]) if record else 0

    # =================================================
    # SYNC
    # =================================================

    def sync(self, force: bool = False) -> Dict:
        """
        Embed every ontology class into MultiMillionOntologyConcept.

        force=False (default): skip classes that already have an embedding.
        force=True: re-embed every class.
        """
        started_at = _utc_now_iso()
        started = time.monotonic()

        documents = self.extract_annotations()
        existing = set() if force else self.get_embedded_node_names()

        processed = 0
        failed = 0
        skipped = 0

        for document in documents:
            name = document["node_name"]

            if not force and name in existing:
                skipped += 1
                continue

            try:
                self.process_document(document)
                processed += 1
            except Exception:
                failed += 1
                logger.exception("v2 embedding failed for %s", name)

        self.ensure_vector_index()

        return {
            "status": "completed" if failed == 0 else "completed_with_errors",
            "processed": processed,
            "failed": failed,
            "skipped": skipped,
            "duration_seconds": round(time.monotonic() - started, 3),
            "started_at": started_at,
        }

    def close(self) -> None:
        if self.driver:
            self.driver.close()


def run_sync_v2(force: bool = False) -> Dict:
    """Run one v2 sync with its own driver, closed afterwards."""
    with _sync_lock:
        service = OntologyEmbeddingSyncV2()
        try:
            return service.sync(force=force)
        finally:
            service.close()


def status_v2() -> Dict:
    """Report the v2 copy's file, label, index and embedding coverage."""
    settings = get_settings()
    owl_file = _resolve_owl_path(settings["owl_multi_million_file"])

    service = OntologyEmbeddingSyncV2()
    try:
        concept_count = len(service.extract_annotations())
        embedded_count = service.count_embedded_nodes()
    finally:
        service.close()

    return {
        "owl_file": str(owl_file),
        "label": NODE_LABEL,
        "vector_index": VECTOR_INDEX_NAME,
        "concept_count": concept_count,
        "embedded_count": embedded_count,
    }
