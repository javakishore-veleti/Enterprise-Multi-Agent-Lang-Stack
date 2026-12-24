# 01 OWL Neo4j embeddings

Sequence diagram for the OWL embeddings sync. It creates one `OntologyConcept` node per OWL class in Neo4j, stores its embedding vector, and makes sure the vector index exists.

Triggered by `POST /embedding/sync`, which the Embeddings Sync page in the admin console calls.

| File | Use |
|------|-----|
| `owl-embeddings-sequence.svg` | Rendered image, shown below |
| `owl-embeddings-sequence.drawio` | Editable source. Open in [draw.io](https://app.diagrams.net) (File → Open) |

![OWL embeddings sync sequence](owl-embeddings-sequence.svg)

Source: `services/embedding_service.py` (`synchronize_embeddings`, `extract_annotations`, `generate_embedding`, `store_embedding`, `ensure_vector_index`), `routers/embedding.py`, `services/embedding_sync_log.py`.

Notes:
- Incremental mode (the default) skips classes that already have an embedding. `force=true` re-embeds everything.
- A failure on one class is counted and the loop continues.
- Every run is recorded in `data/embedding_sync_log.json`, including failed runs.

## Multi-million ontology concepts in Neo4j

The multi-million copy of the ontology is stored as `MultiMillionOntologyConcept` nodes. They are separate from the sample `OntologyConcept` nodes.

```cypher
// Concepts and how many have an embedding
MATCH (c:MultiMillionOntologyConcept)
RETURN count(c) AS concepts, count(c.embedding) AS embedded
```

```cypher
// Concept names
MATCH (c:MultiMillionOntologyConcept)
RETURN c.name AS concept
ORDER BY concept
```
