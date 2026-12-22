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

## API sequence diagrams

These diagrams show what happens after a client calls each API group. Every request enters FastAPI first. Clinical and ontology routes check `X-API-Key`. Agent, enterprise, and document routes also check tenant and role headers.

### Shared gates

Most routes share the same entry path: authenticate, then hand off to the route handler.

```mermaid
sequenceDiagram
    participant C as Client
    participant API as FastAPI
    participant Auth as API key / RBAC
    participant H as Route handler

    C->>API: HTTP request
    alt System, ontology, SPARQL, Neo4j, embedding, SHACL
        API->>Auth: verify_api_key(X-API-Key)
        Auth-->>API: allow or 401
    else Agent, enterprise, documents
        API->>Auth: require_tenant + require_permission
        Auth-->>API: tenant/role or 401/403
    end
    API->>H: call handler
    H-->>C: JSON / HTML / text
```

### System and OWL reads

`GET /` and `GET /health` return service status. Ontology, patient, doctor, and clinical GET routes load `healthcare_ontology.owl` and return classes, individuals, or relations.

#### Ontology and domain reads

```mermaid
sequenceDiagram
    participant C as Client
    participant API as FastAPI
    participant Onto as HealthcareOntology
    participant OWL as healthcare_ontology.owl

    C->>API: GET /classes or /patients or /stats ...
    API->>Onto: get_ontology()
    Onto->>OWL: load OWL if needed
    OWL-->>Onto: graph
    Onto-->>API: classes, individuals, or relations
    API-->>C: JSON
```

#### Metrics and jobs

`GET /metrics` returns in-process counters. `GET /jobs/{job_id}` reads the in-memory job store.

```mermaid
sequenceDiagram
    participant C as Client
    participant API as FastAPI
    participant Store as job_store / metrics

    C->>API: GET /metrics or /jobs/{job_id}
    API->>Store: snapshot() or get(job_id)
    Store-->>API: counters or job record
    API-->>C: JSON or 404
```

### SPARQL

SPARQL routes either run a submitted query or generate one from natural language, then validate it before execution.

#### POST /sparql

```mermaid
sequenceDiagram
    participant C as Client
    participant API as FastAPI
    participant Val as SparqlQueryValidator
    participant Onto as HealthcareOntology

    C->>API: POST /sparql {query}
    API->>Val: run_all_checks(query)
    alt invalid
        Val-->>API: rejected
        API-->>C: 4xx
    else valid
        API->>Val: execute_with_timeout
        Val->>Onto: execute_sparql
        Onto-->>API: results
        API-->>C: {sparql, results}
    end
```

#### POST /llm-query

`POST /nl-query` uses the same path and returns deprecation headers.

```mermaid
sequenceDiagram
    participant C as Client
    participant API as FastAPI
    participant RL as Rate limiter
    participant Cache as query_cache
    participant Gen as SparqlGenerator
    participant LLM as Ollama
    participant Onto as HealthcareOntology

    C->>API: POST /llm-query {question}
    API->>RL: check client key
    API->>Cache: lookup question
    alt cache hit
        Cache-->>API: cached payload
    else miss
        API->>Gen: generate_and_validate
        Gen->>LLM: generate SPARQL
        LLM-->>Gen: SPARQL
        loop up to 3 attempts
            Gen->>Onto: validate and execute
            Onto-->>Gen: results or error
            Gen->>LLM: repair if invalid
        end
        Gen->>Cache: store result
    end
    API-->>C: question, sparql, results
```

#### POST /llm-query/async

```mermaid
sequenceDiagram
    participant C as Client
    participant API as FastAPI
    participant Jobs as job_store
    participant Gen as SparqlGenerator

    C->>API: POST /llm-query/async
    API->>Jobs: submit llm-query
    Jobs-->>API: job_id
    API-->>C: {job_id, status_url}
    Jobs->>Gen: generate_and_validate in background
    C->>API: GET /jobs/{job_id}
    API->>Jobs: get(job_id)
    Jobs-->>C: queued / running / completed / failed
```

### Neo4j and Cypher

These routes export or load the ontology graph, translate queries, or execute validated Cypher.

#### Export, load, and health

```mermaid
sequenceDiagram
    participant C as Client
    participant API as FastAPI
    participant Onto as HealthcareOntology
    participant Exp as Neo4jExporter
    participant N4 as Neo4j

    C->>API: GET /neo4j/export
    API->>Onto: export_neo4j_cypher()
    Onto-->>C: Cypher text

    C->>API: POST /neo4j/load
    API->>Exp: export()
    Exp->>Onto: read individuals and relations
    Exp->>N4: create nodes, properties, relationships
    N4-->>C: load stats

    C->>API: GET /neo4j/health
    API->>N4: connectivity check
    N4-->>C: health
```

#### POST /sparql-to-cypher

```mermaid
sequenceDiagram
    participant C as Client
    participant API as FastAPI
    participant SV as SPARQL validator
    participant Bridge as SparqlToCypher
    participant CV as Cypher validator
    participant N4 as Neo4j

    C->>API: POST /sparql-to-cypher {query}
    API->>SV: run_all_checks
    API->>Bridge: query(sparql)
    Bridge->>Bridge: generate Cypher
    Bridge->>N4: execute Cypher
    N4-->>Bridge: rows
    API->>CV: validate generated Cypher
    opt rewritten with LIMIT
        API->>N4: re-execute rewritten Cypher
    end
    API-->>C: cypher + results
```

#### POST /nl-to-cypher

`POST /nl-to-cypher/async` uses the same job-store pattern as `/llm-query/async`.

```mermaid
sequenceDiagram
    participant C as Client
    participant API as FastAPI
    participant RL as Rate limiter
    participant Cache as query_cache
    participant Gen as CypherGenerator
    participant LLM as Ollama
    participant Val as CypherQueryValidator

    C->>API: POST /nl-to-cypher {question}
    API->>RL: check
    API->>Cache: lookup
    alt miss
        Gen->>LLM: generate Cypher
        loop up to 3 attempts
            Gen->>Val: validate
            Gen->>LLM: repair if invalid
        end
        Gen->>Cache: store
    end
    API-->>C: generated_cypher
```

#### POST /execute-cypher

```mermaid
sequenceDiagram
    participant C as Client
    participant API as FastAPI
    participant Val as CypherQueryValidator
    participant N4 as Neo4j

    C->>API: POST /execute-cypher {cypher}
    API->>Val: safety, schema, LIMIT, optional EXPLAIN
    alt invalid or write query
        API-->>C: 4xx
    else valid
        API->>N4: execute_cypher
        N4-->>C: {cypher, results}
    end
```

### Embeddings

Embedding routes sync ontology vectors, check the model, and run semantic search.

```mermaid
sequenceDiagram
    participant C as Client
    participant API as FastAPI
    participant Emb as EmbeddingService
    participant OWL as Ontology
    participant LLM as Ollama
    participant N4 as Neo4j

    C->>API: POST /embedding/sync?force=
    API->>Emb: synchronize_embeddings
    Emb->>OWL: extract annotations
    Emb->>N4: skip already embedded if incremental
    loop each concept
        Emb->>LLM: embed text
        Emb->>N4: store vector
    end
    API-->>C: processed / failed / skipped

    C->>API: GET /embedding/health
    Emb->>LLM: test embedding
    LLM-->>C: model + dimensions

    C->>API: GET /embedding/search or /similar/{concept}
    Emb->>LLM: embed query
    Emb->>N4: vector search
    N4-->>C: top_k concepts
```

### SHACL

SHACL routes load shapes, validate RDF or the project ontology, and return the last report.

```mermaid
sequenceDiagram
    participant C as Client
    participant API as FastAPI
    participant Val as ShaclValidator
    participant Shapes as SHACL shapes
    participant OWL as OWL / RDF data

    C->>API: GET /validation/health
    API->>Val: health()
    Val-->>C: shapes and data status

    C->>API: POST /validate or /validate/ontology or /validate/file
    API->>Val: load shapes + RDF
    Val->>Shapes: load selected shapes
    Val->>OWL: load ontology, inline RDF, or upload
    Val->>Val: pySHACL validate
    Val-->>API: summary + violations
    API->>API: store last report
    API-->>C: JSON report

    C->>API: GET /validation/report?format=json|html
    API-->>C: last report or 404
```

### Multi-agent

Agent routes run the LangGraph pipeline, pause for human approval when needed, and expose job, state, and memory lookups.

#### POST /agent/query

```mermaid
sequenceDiagram
    participant C as Client
    participant API as FastAPI
    participant RBAC as Tenant + RBAC
    participant G as Guardrails
    participant Graph as LangGraph
    participant Plan as Planner
    participant Onto as Ontology agent
    participant Q as Query agent
    participant V as Validation agent
    participant HITL as Human gate
    participant Exec as Execution
    participant Resp as Response agent
    participant Mem as KG memory

    C->>API: POST /agent/query
    API->>RBAC: tenant, role, API key
    API->>API: rate limit + cost budget
    API->>G: check_input(question)
    API->>Mem: ensure_schema
    API->>Graph: invoke(state)
    Graph->>Plan: choose cypher / sparql / ontology_only
    Graph->>Onto: hybrid retrieve + memory
    Graph->>Q: generate query
    Graph->>V: validate query
    alt invalid and retries left
        V-->>Q: repair
    end
    Graph->>HITL: approve if required
    alt awaiting approval
        HITL-->>C: interrupted + thread_id
    else approved
        HITL->>Exec: run SPARQL, Cypher, or concepts
        Exec->>Resp: results
        Resp->>Mem: save turn
        Resp-->>C: answer, citations, trace
    end
```

#### POST /agent/resume

```mermaid
sequenceDiagram
    participant C as Client
    participant API as FastAPI
    participant Graph as LangGraph
    participant HITL as Human gate
    participant Exec as Execution
    participant Resp as Response agent

    C->>API: POST /agent/resume {thread_id, decision}
    API->>Graph: get_state(thread_id)
    alt unknown or not waiting
        API-->>C: 404 or 400
    else waiting
        API->>Graph: Command(resume=decision)
        Graph->>HITL: approved or rejected
        alt rejected
            HITL->>Resp: rejected answer
        else approved
            HITL->>Exec: execute validated query
            Exec->>Resp: results
        end
        Resp-->>C: final payload
    end
```

#### Async jobs, state, and memory

```mermaid
sequenceDiagram
    participant C as Client
    participant API as FastAPI
    participant Jobs as job_store
    participant Graph as LangGraph
    participant Mem as KG memory

    C->>API: POST /agent/query/async
    API->>Jobs: submit agent-query
    API-->>C: job_id, thread_id, status_url
    Jobs->>Graph: invoke in background

    C->>API: GET /agent/jobs/{job_id}
    Jobs-->>C: job record

    C->>API: GET /agent/state/{thread_id}
    Graph-->>C: checkpoint + next nodes

    C->>API: GET /agent/memory/{session_id}
    Mem-->>C: prior context

    C->>API: GET /agent/health
    API-->>C: node list and features
```

### Enterprise

Enterprise routes cover tenancy, ontology versions, hybrid retrieval, guardrails, workflows, evaluation, and monitoring.

#### Tenants, ontologies, and monitoring

```mermaid
sequenceDiagram
    participant C as Client
    participant API as FastAPI
    participant RBAC as RBAC
    participant Reg as Tenant / ontology registry
    participant Cost as cost_tracker
    participant Mon as monitor

    C->>API: GET /enterprise/health
    API-->>C: capabilities + observability

    C->>API: GET /enterprise/tenants
    API->>RBAC: ontology:read
    API->>Reg: list tenants
    Reg-->>C: tenants

    C->>API: POST /enterprise/tenants
    API->>RBAC: admin
    API->>Reg: upsert tenant
    Reg-->>C: ok

    C->>API: GET /enterprise/ontologies
    API->>Reg: list for tenant
    Reg-->>C: ontologies

    C->>API: POST .../versions or .../activate/{version}
    API->>RBAC: ontology:write
    API->>Reg: publish or activate
    Reg-->>C: ontology record

    C->>API: GET /enterprise/cost or /monitoring
    API->>Cost: summary
    API->>Mon: snapshot
    API-->>C: metrics

    C->>API: GET /enterprise/metrics
    Mon-->>C: Prometheus text
```

#### Guardrails and hybrid search

```mermaid
sequenceDiagram
    participant C as Client
    participant API as FastAPI
    participant G as Guardrails
    participant Hyb as hybrid_retrieve
    participant Emb as Embeddings
    participant Onto as OWL
    participant N4 as Neo4j

    C->>API: POST /enterprise/guardrails/check
    API->>G: check_input(text)
    G-->>C: allowed, flags, redacted text

    C->>API: POST /enterprise/hybrid-search
    API->>Hyb: query, top_k
    Hyb->>Emb: vector search
    Hyb->>Onto: keyword match
    Hyb->>N4: neighborhood expand
    Hyb->>Hyb: reciprocal rank fusion
    Hyb-->>C: fused results
```

#### Workflows and evaluation

```mermaid
sequenceDiagram
    participant C as Client
    participant API as FastAPI
    participant WF as workflows
    participant Jobs as job_store
    participant Eval as evaluation
    participant Plan as planner heuristic
    participant G as Guardrails
    participant LS as LangSmith

    C->>API: GET /enterprise/workflows
    WF-->>C: workflow names

    C->>API: POST /enterprise/workflows/run
    API->>WF: enqueue_workflow
    WF->>Jobs: submit
    API-->>C: job_id
    C->>API: GET /enterprise/jobs/{job_id}
    Jobs-->>C: job record

    C->>API: POST /enterprise/eval/run
    loop each default case
        Eval->>G: check_input
        Eval->>Plan: heuristic plan
    end
    Eval-->>C: eval summary

    C->>API: POST /enterprise/eval/langsmith-dataset
    Eval->>LS: push DEFAULT_CASES
    LS-->>C: dataset result
```

### Documents

Document routes ingest uploaded text, ground chunks to ontology concepts, and retrieve those sections later.

```mermaid
sequenceDiagram
    participant C as Client
    participant API as FastAPI
    participant RBAC as Tenant + RBAC
    participant Emb as EmbeddingService
    participant Ing as document_ingestor
    participant LLM as Ollama
    participant N4 as Neo4j

    C->>API: POST /documents/upload
    API->>RBAC: tenant + ontology:write
    API->>Emb: ensure_vector_index
    API->>Ing: ingest file
    Ing->>Ing: extract text and chunk
    loop each chunk
        Ing->>LLM: embed chunk
        Ing->>Emb: nearest ontology concepts
        Ing->>N4: DocumentSection GROUNDS_IN OntologyConcept
    end
    Ing-->>C: document_id and grounding stats

    C->>API: POST /documents/graphrag/retrieve
    API->>Emb: similarity search concepts
    API->>N4: sections grounded to those concepts
    N4-->>C: ontology hits + document sections
```

## Further reading

- [`health_care_ontology_app/readme.md`](health_care_ontology_app/readme.md) — application setup and API notes
- [`health_care_ontology_app/system_design.md`](health_care_ontology_app/system_design.md) — architecture reference
- [`health_care_ontology_app/COURSE_SETUP.md`](health_care_ontology_app/COURSE_SETUP.md) — student setup guide
- [`health_care_ontology_app/COURSE_STRUCTURE.md`](health_care_ontology_app/COURSE_STRUCTURE.md) — course module outline

## License

Apache License 2.0. See [`LICENSE`](LICENSE).
