# Healthcare Ontology Platform

This application turns a healthcare OWL ontology into a working API and demo UI. You can browse clinical concepts, ask questions in natural language, query Neo4j, validate RDF with SHACL, and run a LangGraph multi-agent pipeline with optional human approval.

It is built for the Udemy course labs: start with ontology reads, then add SPARQL, local LLM query generation, graph search, and agent orchestration.

## Overview

The stack is local-first:

- **FastAPI** exposes the HTTP API.
- **Owlready2 / RDFLib** load and query `healthcare_ontology.owl`.
- **Ollama** generates SPARQL/Cypher and embeddings.
- **Neo4j** stores the property graph, vectors, and agent memory.
- **LangGraph** coordinates planner, ontology, query, validation, human-gate, execution, and response agents.
- **Streamlit** provides a simple demo UI on top of the API.

## Features

| Layer | Capability |
|-------|------------|
| Ontology | Classes, individuals, graph traversal, RDF triples |
| SPARQL | Query OWL/RDF directly |
| LLM | Natural language → SPARQL or Cypher |
| Neo4j | Export, load, translate, and execute Cypher |
| Embeddings | `nomic-embed-text` vectors + Neo4j vector index |
| SHACL | Shape validation for ontology and uploaded RDF |
| Multi-agent | Planner → Ontology → Query → Validation → HITL → Execution → Response |
| Enterprise | Tenancy, RBAC, guardrails, hybrid retrieval, monitoring |

## Prerequisites

- Python 3.13+
- Ollama
- Neo4j Desktop or Neo4j 5.x
- Application dependencies from `requirements.txt`

## Local setup

### Install packages

```bash
cd health_care_ontology_app
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### Configure the environment

From `health_care_ontology_app/`, create a `.env` file:

```env
NEO4J_URI=bolt://localhost:7687
NEO4J_USERNAME=neo4j
NEO4J_PASSWORD=your_password
NEO4J_DATABASE=hcontology
OLLAMA_MODEL=qwen2.5:latest
EMBEDDING_MODEL=nomic-embed-text:latest
```

`NEO4J_DATABASE` is the database name inside Neo4j, not the Desktop instance name.

Optional: set `API_KEY` to require `X-API-Key` on protected routes. Leave it empty for local development.

### Start Ollama models

```bash
ollama pull qwen2.5:latest
ollama pull nomic-embed-text:latest
ollama serve
```

### Run the API

```bash
cd health_care_ontology_app
uvicorn api:app --reload --host 127.0.0.1 --port 8000
```

Swagger UI: http://127.0.0.1:8000/docs

### Run the Streamlit UI

Start the API first, then:

```bash
streamlit run streamlit_app.py
```

UI: http://127.0.0.1:8501

### Prepare semantic search

```http
POST /embedding/sync
GET /embedding/search?query=diabetes&top_k=5
```

## API reference

### System

| Method | Path | Description |
|--------|------|-------------|
| GET | `/` | Service info |
| GET | `/health` | API health |
| GET | `/stats` | Ontology counts |
| GET | `/metrics` | Validation / LLM counters |
| GET | `/jobs/{id}` | Async job status |

### Ontology and clinical data

| Method | Path | Description |
|--------|------|-------------|
| GET | `/classes`, `/individuals`, `/search` | Ontology metadata and text search |
| GET | `/patients`, `/doctors` | Domain records |
| GET | `/appointments`, `/diagnoses`, `/treatments` | Clinical collections |

### SPARQL and natural language

| Method | Path | Description |
|--------|------|-------------|
| POST | `/sparql` | Run validated SPARQL |
| POST | `/llm-query` | Natural language → SPARQL |
| POST | `/llm-query/async` | Enqueue NL → SPARQL |
| POST | `/nl-query` | Deprecated alias for `/llm-query` |

### Neo4j and Cypher

| Method | Path | Description |
|--------|------|-------------|
| GET | `/neo4j/health` | Neo4j connectivity |
| GET | `/neo4j/export` | Export ontology as Cypher |
| POST | `/neo4j/load` | Load OWL data into Neo4j |
| POST | `/sparql-to-cypher` | Translate SPARQL and execute |
| POST | `/nl-to-cypher` | Natural language → Cypher |
| POST | `/nl-to-cypher/async` | Enqueue NL → Cypher |
| POST | `/execute-cypher` | Run validated read-only Cypher |

### Embeddings

| Method | Path | Description |
|--------|------|-------------|
| POST | `/embedding/sync` | Sync ontology concepts into Neo4j vectors |
| GET | `/embedding/health` | Embedding model health |
| GET | `/embedding/search` | Semantic concept search |
| GET | `/embedding/similar/{concept}` | Similar concepts |

### SHACL validation

| Method | Path | Description |
|--------|------|-------------|
| POST | `/validate` | Validate inline RDF |
| POST | `/validate/file` | Validate an uploaded RDF/OWL file |
| POST | `/validate/ontology` | Validate `healthcare_ontology.owl` |
| GET | `/validation/report` | Last validation report |
| GET | `/validation/health` | SHACL engine health |

### Multi-agent

| Method | Path | Description |
|--------|------|-------------|
| GET | `/agent/health` | Graph nodes and feature flags |
| POST | `/agent/query` | Run the agent pipeline |
| POST | `/agent/query/async` | Background agent run |
| GET | `/agent/jobs/{job_id}` | Poll an async agent job |
| POST | `/agent/resume` | Approve or reject a paused run |
| GET | `/agent/state/{thread_id}` | Inspect checkpointed state |
| GET | `/agent/memory/{session_id}` | Conversation memory |

### Enterprise and documents

| Method | Path | Description |
|--------|------|-------------|
| GET | `/enterprise/health` | Capability and observability status |
| POST | `/enterprise/hybrid-search` | Graph + vector retrieval |
| POST | `/enterprise/eval/run` | Offline agent evaluation |
| POST | `/enterprise/workflows/run` | Background workflows |
| POST | `/documents/upload` | Ingest and ground a document |
| POST | `/documents/graphrag/retrieve` | Retrieve grounded document sections |

Enterprise and agent routes accept `X-Tenant-ID`, `X-Role`, `X-User-ID`, and optional `X-API-Key`.

Example requests: [`examples/requests.http`](examples/requests.http)

## SHACL and OWL responsibilities

OWL owns class hierarchy and reasoning. SHACL owns instance checks such as required fields, patterns, and business rules.

| Concern | Authoritative layer |
|---------|---------------------|
| Class hierarchy and inferred facts | OWL + reasoner |
| Instance well-formedness | SHACL |
| Business rules, such as allergy conflicts | SHACL (`medication_shapes.ttl`) |

Shapes are merged from `shapes/` using `shapes/shapes_manifest.ttl`. Set `SHACL_VALIDATION_MODE=warn` or `strict`.

## Project structure

```
health_care_ontology_app/
├── api.py
├── streamlit_app.py
├── agents/
├── routers/
├── services/
├── core/
├── enterprise/
├── shapes/
├── data/sample_instances/
├── tests/
├── healthcare_ontology.owl
└── requirements.txt
```

## Docker

```bash
docker compose -f docker_compose.yaml up --build
```

- API: http://localhost:8000
- Streamlit: http://localhost:8501

Neo4j still needs to be running locally, or start it with `docker compose --profile neo4j`.

## Troubleshooting

| Problem | Fix |
|---------|-----|
| 500 on `/neo4j/health` | Check `NEO4J_DATABASE` matches an existing database name |
| Empty embedding search | Run `POST /embedding/sync` first |
| Missing vector index | Use Neo4j 5.11+; the index is created on sync/search |
| LLM timeout | `/llm-query` and `/nl-to-cypher` can take 1–3 minutes |
| Stale API after a code change | Stop uvicorn fully and confirm port 8000 is free |

## Sequence diagrams

API sequence diagrams are in the repository [`README.md`](../README.md#api-sequence-diagrams), grouped by API section.

## Course materials

- [COURSE_SETUP.md](COURSE_SETUP.md) — student setup guide
- [COURSE_STRUCTURE.md](COURSE_STRUCTURE.md) — module outline
- [system_design.md](system_design.md) — architecture reference

## License

Apache License 2.0. See the repository [`LICENSE`](../LICENSE).
