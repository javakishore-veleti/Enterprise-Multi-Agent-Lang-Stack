# Design

Design notes and sequence diagrams for the healthcare ontology platform. Each numbered folder covers one concept and has its own README that renders its diagram.

## Contents

- [01 OWL Neo4j embeddings](01-OWL-Neo4J-Embeddings/README.md): sequence diagram for `POST /embedding/sync`.
- [02 Neo4J graph load](02-Neo4J-Graph-Load/README.md): sequence diagram for `POST /neo4j/load`.
- [03 Patient batch populate](03-Patient-Batch-Populate/README.md): sequence diagram for loading staged patient batches into Neo4j under `/v2`.
- [04 Patient question agent](04-Patient-Question-Agent/README.md): how the free-text question agent on the patient details page works (v2: tool loop, schema read from Neo4j, answer check), and its question set. Text design, no diagram yet.
- [05 Ollama models and system settings](05-Ollama-Models-And-System-Settings/README.md): install check and install test for the Ollama models, the settings store, the DAO layer, and the Dashboard page.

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

## Checking the multi-million schemas in Neo4j

Run these in Neo4j Desktop's Query tab. They only read data.

**Schema constraints and indexes**

```cypher
SHOW CONSTRAINTS YIELD name, labelsOrTypes, properties
WHERE name IN ['patient_id_unique', 'branch_code_unique', 'multi_million_ontology_concept_name_unique']
RETURN name, labelsOrTypes, properties
```

```cypher
SHOW INDEXES YIELD name, labelsOrTypes, properties, state
WHERE name IN ['patient_branch_code_idx', 'multi_million_ontology_concept_embeddings']
RETURN name, labelsOrTypes, properties, state
```

**Schema status records** (one per schema, written by the Create schema buttons)

```cypher
MATCH (m:SchemaMeta)
WHERE m.name IN ['multi_million_patient_schema', 'multi_million_ontology_embeddings']
RETURN m.name AS schema, m.version AS version, m.updated_at AS updated_at
```
