# 02 Neo4J graph load

Sequence diagram for writing the ontology's individuals and their relationships into Neo4j as a native property graph. Patients, rooms, diagnoses and so on become nodes, data properties become node properties, and object properties become relationships.

Triggered by `POST /neo4j/load`, which the Neo4j Graph Load page calls after the user confirms.

| File | Use |
|------|-----|
| `neo4j-load-sequence.svg` | Rendered image, shown below |
| `neo4j-load-sequence.drawio` | Editable source. Open in [draw.io](https://app.diagrams.net) (File → Open) |

![Neo4j graph load sequence](neo4j-load-sequence.svg)

Source: `services/neo4j_exporter.py` (`export`, `_create_nodes`, `_add_properties`, `_create_relationships`), `routers/neo4j.py`.

Notes:
- Writes use `MERGE`, so running the load again updates nodes and relationships instead of duplicating them.
- Node labels come from each individual's OWL class. Relationship types are the object-property names in upper case, for example `HASDIAGNOSIS`.
- Data property values are stored as strings.
- The load never deletes data. `clear_database()` exists in the exporter but this route does not call it.

This graph is separate from the embeddings in [01 OWL Neo4j embeddings](../01-OWL-Neo4J-Embeddings/README.md). The load does not create embeddings, and the sync does not create individuals.
