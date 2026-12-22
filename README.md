# Enterprise Multi-Agent Lang Stack

This repository is a hands-on healthcare knowledge-graph project. It combines an OWL ontology, FastAPI services, local LLMs, Neo4j, and a LangGraph multi-agent pipeline so you can explore clinical concepts, generate queries from natural language, and validate the results.

The main application lives in [`health_care_ontology_app/`](health_care_ontology_app/). Use this README as the project entry point; the app folder has the runnable API, UI, ontology, shapes, and tests.

## What you can do here

- Browse patients, doctors, diagnoses, and treatments from the healthcare OWL ontology.
- Run SPARQL against RDF, or ask a question in plain English and let Ollama generate SPARQL or Cypher.
- Load the ontology into Neo4j and execute validated graph queries.
- Sync ontology embeddings and search concepts semantically.
- Validate RDF/OWL instances with SHACL shapes.
- Run a multi-agent flow: plan, retrieve ontology context, generate a query, validate, optionally pause for human approval, execute, and answer.

## Repository layout

```
Enterprise-Multi-Agent-Lang-Stack/
├── README.md                      # Project overview and setup
├── pyproject.toml                 # uv / Python project metadata
├── health_care_ontology_app/      # Healthcare ontology application
│   ├── api.py                     # FastAPI entry point
│   ├── streamlit_app.py           # Demo UI
│   ├── healthcare_ontology.owl    # OWL ontology
│   ├── agents/                    # LangGraph nodes, state, memory
│   ├── routers/                   # HTTP route modules
│   ├── services/                  # Ontology, SPARQL, Cypher, embeddings
│   ├── core/                      # Config, auth, validators, SHACL
│   ├── enterprise/                # Tenancy, RBAC, guardrails, monitoring
│   ├── shapes/                    # SHACL shapes
│   └── tests/                     # API and validation tests
└── LICENSE
```

## Prerequisites

- Python 3.13+
- [uv](https://docs.astral.sh/uv/) or `pip`
- [Ollama](https://ollama.com/) for local LLM and embedding models
- Neo4j 5.x for graph queries, embeddings, and agent memory
- Git

## Quick start

### 1. Install dependencies

```bash
git clone https://github.com/javakishore-veleti/Enterprise-Multi-Agent-Lang-Stack.git
cd Enterprise-Multi-Agent-Lang-Stack
uv venv
source .venv/bin/activate
uv pip install -r health_care_ontology_app/requirements.txt
```

### 2. Start local models

```bash
ollama pull qwen2.5:latest
ollama pull nomic-embed-text:latest
ollama serve
```

### 3. Configure Neo4j

Create a `.env` file in `health_care_ontology_app/` with your local Neo4j settings:

```env
NEO4J_URI=bolt://localhost:7687
NEO4J_USERNAME=neo4j
NEO4J_PASSWORD=your_password
NEO4J_DATABASE=hcontology
OLLAMA_MODEL=qwen2.5:latest
EMBEDDING_MODEL=nomic-embed-text:latest
```

`NEO4J_DATABASE` is the database name inside Neo4j, not the Desktop instance name.

### 4. Run the API and UI

```bash
cd health_care_ontology_app
uvicorn api:app --reload --host 127.0.0.1 --port 8000
```

In a second terminal:

```bash
cd health_care_ontology_app
streamlit run streamlit_app.py
```

- API docs: http://127.0.0.1:8000/docs
- Streamlit UI: http://127.0.0.1:8501

### 5. First semantic-search setup

```http
POST /embedding/sync
GET /embedding/search?query=diabetes&top_k=5
```

## How a request moves through the system

1. FastAPI receives the HTTP request and applies API-key or tenant/role checks.
2. Ontology routes read `healthcare_ontology.owl` through Owlready2 / RDFLib.
3. Natural-language routes call Ollama, then validate the generated SPARQL or Cypher.
4. Graph routes execute read-only Cypher in Neo4j.
5. Agent routes run the LangGraph pipeline and can pause for human approval before execution.

## API map

| Area | Example routes | Purpose |
|------|----------------|---------|
| System | `GET /health`, `GET /stats` | Service status and ontology counts |
| Ontology | `GET /classes`, `GET /patients`, `GET /search` | OWL browsing and text search |
| SPARQL | `POST /sparql`, `POST /llm-query` | Direct SPARQL and NL → SPARQL |
| Neo4j | `POST /neo4j/load`, `POST /nl-to-cypher` | Graph load, translation, and Cypher |
| Embeddings | `POST /embedding/sync`, `GET /embedding/search` | Vector index and semantic search |
| SHACL | `POST /validate/ontology` | Instance and ontology validation |
| Agents | `POST /agent/query`, `POST /agent/resume` | Multi-agent query and HITL |
| Enterprise | `POST /enterprise/hybrid-search` | Tenancy, hybrid retrieval, monitoring |
| Documents | `POST /documents/upload` | Ground uploaded text to ontology concepts |

Sample calls are in [`health_care_ontology_app/examples/requests.http`](health_care_ontology_app/examples/requests.http).

## Multi-agent pipeline

The intended agent path is:

```
Planner → Ontology → Query → Validation ⇄ retry
        → Human gate → Execution → Response
```

`POST /agent/query` starts a run. If approval is required, the graph pauses and `POST /agent/resume` continues or rejects execution.

## Validation and safety

SPARQL and Cypher requests go through safety, schema, and limit checks before execution. SHACL shapes in `health_care_ontology_app/shapes/` cover instance rules that OWL reasoning does not own, such as required fields and allergy constraints.

## Tests

```bash
cd health_care_ontology_app
pytest
```

## Sequence diagrams

API request flows are saved as PNG images in [`docs/sequence-diagrams/`](docs/sequence-diagrams/README.md).

## Further reading

- [`docs/sequence-diagrams/README.md`](docs/sequence-diagrams/README.md) — sequence diagram images for each API flow
- [`health_care_ontology_app/readme.md`](health_care_ontology_app/readme.md) — application setup and API notes
- [`health_care_ontology_app/system_design.md`](health_care_ontology_app/system_design.md) — architecture reference
- [`health_care_ontology_app/COURSE_SETUP.md`](health_care_ontology_app/COURSE_SETUP.md) — student setup guide
- [`health_care_ontology_app/COURSE_STRUCTURE.md`](health_care_ontology_app/COURSE_STRUCTURE.md) — course module outline

## License

Apache License 2.0. See [`LICENSE`](LICENSE).
