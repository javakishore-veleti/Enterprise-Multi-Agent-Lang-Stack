# Design

Design notes and sequence diagrams for the healthcare ontology platform. Each numbered folder covers one concept and has its own README that renders its diagram.

## Contents

- [01 OWL Neo4j embeddings](01-OWL-Neo4J-Embeddings/README.md): sequence diagram for `POST /embedding/sync`.
- [02 Neo4J graph load](02-Neo4J-Graph-Load/README.md): sequence diagram for `POST /neo4j/load`.
- [03 Patient batch populate](03-Patient-Batch-Populate/README.md): sequence diagram for loading staged patient batches into Neo4j under `/v2`.

## Sequence diagrams

### 01 OWL Neo4j embeddings

![OWL embeddings sync sequence](01-OWL-Neo4J-Embeddings/owl-embeddings-sequence.svg)

Editable source: [`01-OWL-Neo4J-Embeddings/owl-embeddings-sequence.drawio`](01-OWL-Neo4J-Embeddings/owl-embeddings-sequence.drawio)

### 02 Neo4J graph load

![Neo4j graph load sequence](02-Neo4J-Graph-Load/neo4j-load-sequence.svg)

Editable source: [`02-Neo4J-Graph-Load/neo4j-load-sequence.drawio`](02-Neo4J-Graph-Load/neo4j-load-sequence.drawio)

### 03 Patient batch populate

![Patient batch populate sequence](03-Patient-Batch-Populate/patient-batch-populate-sequence.svg)

Editable source: [`03-Patient-Batch-Populate/patient-batch-populate-sequence.drawio`](03-Patient-Batch-Populate/patient-batch-populate-sequence.drawio)
