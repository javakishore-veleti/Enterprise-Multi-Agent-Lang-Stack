# Sequence diagrams: OWL embeddings and Neo4j graph load

These two sequence diagrams show how the healthcare ontology gets into Neo4j. The first covers vector embeddings. The second covers the native property graph.

Each diagram is stored in two formats:

| File | Use |
|------|-----|
| `*.svg` | Rendered image shown below and on GitHub |
| `*.drawio` | Editable source. Open it in [draw.io](https://app.diagrams.net) (File → Open) or the draw.io desktop app |

## 1. OWL embeddings sync

Triggered by `POST /embedding/sync` (the Embeddings Sync page in the admin console). It creates one `OntologyConcept` node per OWL class, stores its embedding vector, and makes sure the vector index exists.

![OWL embeddings sync sequence](owl-embeddings-sequence.svg)

Source: `services/embedding_service.py` (`synchronize_embeddings`, `extract_annotations`, `generate_embedding`, `store_embedding`, `ensure_vector_index`), `routers/embedding.py`, `services/embedding_sync_log.py`.

Notes:
- Incremental mode (the default) skips classes that already have an embedding. `force=true` re-embeds everything.
- A failure on one class is counted and the loop continues.
- Every run is recorded in `data/embedding_sync_log.json`, including failed runs.

## 2. Neo4j graph load

Triggered by `POST /neo4j/load` (the Neo4j Graph Load page). It writes the OWL individuals, their data properties and their object-property relationships into Neo4j.

![Neo4j graph load sequence](neo4j-load-sequence.svg)

Source: `services/neo4j_exporter.py` (`export`, `_create_nodes`, `_add_properties`, `_create_relationships`), `routers/neo4j.py`.

Notes:
- Writes use `MERGE`, so running the load again updates nodes and relationships instead of duplicating them.
- Node labels come from each individual's OWL class. Relationship types are the object-property names in upper case, for example `HASDIAGNOSIS`.
- Data property values are stored as strings.
- The load never deletes data. `clear_database()` exists in the exporter but is not called by this route.

## How the two fit together

The embeddings sync writes `OntologyConcept` nodes, which are the vector index for semantic search. The graph load writes the individuals (patients, rooms, diagnoses and so on). The two are independent: the load does not create embeddings, and the sync does not create individuals.
