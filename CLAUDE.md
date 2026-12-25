# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Repository layout

The real project is `health_care_ontology_app/`. The repo root holds only a placeholder `main.py`, a uv `pyproject.toml`/`uv.lock` (a separate, looser dependency set), and the `.venv` that `.vscode/settings.json` and `pyrightconfig.json` point to. The app is installed from `health_care_ontology_app/requirements.txt`, which the README uses.

## Commands

Run everything from `health_care_ontology_app/` unless noted.

```bash
# Install (root .venv already exists; Python 3.13 per README/pyproject, Dockerfile uses 3.11)
uv pip install -r requirements.txt        # or: pip install -r requirements.txt

# Tests (run offline: no Ollama or Neo4j needed)
python -m pytest -q
python -m pytest tests/test_api.py -q                       # one file
python -m pytest tests/test_shacl_validation.py::test_validator_health -q   # one test

# Run the API
uvicorn api:app --reload --host 127.0.0.1 --port 8000

# Streamlit UI (API must already be running)
streamlit run streamlit_app.py

# Angular admin console (API must be running; CORS allows http://localhost:4200)
cd ../Portals/health_care_ontology_admin && npm install && npx ng serve   # Node 22.22+ required

# Local ops from the repo root (root package.json; logic in scripts/ops.mjs, state in gitignored .ops/)
npm run local:middleware:all:start   # FastAPI on :8000 (waits until it responds)
npm run local:portals:all:start      # every Portals/* Angular app, :4200+ (needs Node 22.22.3+; finds an nvm or Homebrew install automatically, or set PORTAL_NODE_BIN)
npm run local:<portals|middleware>:all:status | :stop

# Docker (Neo4j is optional via --profile neo4j)
docker compose -f docker_compose.yaml up --build
```

- Use `python -m pytest`, not bare `pytest`: `-m` puts the app directory on `sys.path`, which the `import api` / `from core...` imports need.
- There is no lint or format config. `pyrightconfig.json` at the repo root is the only type-checker config (venv `.venv`, Python 3.13).
- Run `python -m pytest` before reporting a change as working; that is the only automated check. `system_design.md` mentions `.github/workflows/ci.yml`, but no workflow exists in the repo.
- Real LLM and Neo4j routes need `ollama serve` with `qwen2.5:latest` and `nomic-embed-text:latest`, plus a Neo4j database named by `NEO4J_DATABASE`. Their configuration lives in `health_care_ontology_app/.env`, which is gitignored; don't read it or echo its values.

## Import root

The app directory is the import root: modules import each other as top-level packages (`from core.config import ...`, `from common.dtos... import ...`). Do not use `health_care_ontology_app.` absolute imports inside the app; they break `uvicorn api:app` and the Docker image, which copies only the app directory.

## Embedding sync history

`POST /embedding/sync` appends each run (success or failure) to `data/embedding_sync_log.json` (path overridable with `EMBEDDING_SYNC_LOG_PATH`; gitignored). `GET /embedding/sync/log?limit=` returns runs newest first. The store lives in `services/embedding_sync_log.py`. The Angular console's Data Management > Embeddings Sync page reads it.

## Ollama models and install test

`services/ollama_install.py` checks and installs the Ollama models. `routers/v2_system_ollama.py` exposes `/v2/system/ollama/{status,install,self-test,jobs/{id}}`. Target selection is `OLLAMA_DEPLOYMENT` (`local` default, `each_node`, `dedicated_server`) with `OLLAMA_LOCAL_URL`, `OLLAMA_NODE_URLS`, `OLLAMA_SERVER_URL`. The install test pulls `OLLAMA_TEST_MODEL` (default `qwen2.5:0.5b`) only if missing, sends one prompt, and removes it only if the test pulled it. Design: `Docs/Design/05-Ollama-Models-And-System-Settings`.

## Runtime system settings and DAO layer

Runtime settings are in `ephemeral_data/system_runtime_data/` (contents gitignored; `.gitkeep` committed). `SYSTEM_SETTINGS_STORE` is `json` (default, `system_settings.json`) or `db` (SQLite). The store is loaded into memory at startup by `load_system_settings_cache()` in the API lifespan; writes update the cache and then persist. Data access goes through `core/dao/`: the `SystemSettingsDao` interface and its singleton implementation under `core/dao/system/`, looked up with `get_dao(...)` from `core/dao/objects_factory.py`. DAO methods take one `AppReqCtx` (`common/dtos/app_dtos.py`), which carries `req` and `resp`, each with a `ctxData` dict.

## Angular admin console

`Portals/health_care_ontology_admin/` (Angular 22, SCSS). Top menu: Dashboard, Data Management. Data Management shows a left sidebar with Embeddings Sync; that page runs syncs (incremental or full) and shows the run history on the right. API base URL is set by the `API_BASE_URL` token in `src/app/core/api.tokens.ts`; CORS origins come from `CORS_ORIGINS` (default localhost:4200).

## Architecture (big picture)

**Entry and wiring.** `api.py` loads `.env`, builds the FastAPI app with a `lifespan` that sets the query-cache TTL and configures observability, and mounts the routers in `routers/`. Settings come from one dict returned by `core/config.py:get_settings()` (cached). Add new env-driven settings there, not as scattered `os.getenv` calls. `core/dependencies.py` holds the `lru_cache` singletons for the heavy objects (`HealthcareOntology`, the SPARQL/Cypher generators, the embedding service, the SHACL validator). Routers get them from there.

**Ontology is the data source.** `healthcare_ontology.owl` is loaded by Owlready2 in `services/load_ontology.py` (`HealthcareOntology`). SPARQL runs through RDFLib. `HealthcareOntology.save()` writes the OWL file back, so treat that file as data that code can mutate. `services/neo4j_exporter.py` and `services/sparql_to_cypher.py` project the same data into Neo4j.

**Natural language to query (the main pipeline).** `services/sparql_generator.py` and `services/cypher_generator.py` call Ollama, then retry up to 3 times, feeding validation errors back to the model. Every generated query passes through validators before execution:
- `core/sparql_validator.py`, `core/cypher_validator.py`, and `core/query_validator.py` (schema whitelist, write-query rejection, LIMIT injection). Execution with timeout is in the SPARQL validator path.
- Read-only is enforced here. Write queries are rejected before reaching Neo4j or the RDF store.

Around that pipeline: `core/rate_limit.py` (sliding window, `LLM_RATE_LIMIT_PER_MINUTE`), `core/query_cache.py`, and `core/job_store.py`. The job store is in-memory, so `/…/async` routes that return `/jobs/{id}` lose their jobs on restart.

**Auth.** System, ontology, SPARQL, Neo4j, embedding, and SHACL routes check `X-API-Key` (`core/auth.py`, optional via `API_KEY`). Agent, enterprise, and document routes also require tenant and role headers (`X-Tenant-ID`, `X-Role`, `X-User-ID`), checked by `enterprise/tenancy.py` and `enterprise/rbac.py`. The README sequence diagrams are the most complete description of which route uses which gate.

**SHACL.** `core/shacl_loader.py` merges the shape files in `shapes/` using `shapes/shapes_manifest.ttl`. `core/shacl_validator.py` runs pySHACL in `warn` or `strict` mode (`SHACL_VALIDATION_MODE`). It stores the last report in a module global in `routers/shacl.py`, which is why `tests/conftest.py` resets `shacl_routes._last_report`. OWL owns the class hierarchy; SHACL owns instance rules (required fields, allergy conflicts).

**Multi-agent (LangGraph).** `agents/graph.py:build_agent_graph` wires the nodes in `agents/nodes/`:

```
planner → ontology → query → validation ─┬─ (invalid, retries left) → query
                                          ├─ human_gate (interrupt) → execution → response
                                          ├─ rejected → END
                                          └─ respond_failed → END
```

- Shared state is `AgentState` in `agents/state.py`. Each node returns a partial update.
- The checkpointer is an in-process `MemorySaver`, so paused runs don't survive a restart.
- `routers/agent.py` drives it. `/agent/query` returns an `__interrupt__` payload when approval is needed. `/agent/resume` continues it with `Command(resume=decision)`.
- `agents/memory.py` keeps conversation turns in Neo4j (`AgentSession` / `AgentTurn`, per `system_design.md`).
- `serialize_state` in `graph.py` picks the fields returned to HTTP clients. Keep its key list in sync with `AgentState` field names.

**Enterprise layer.** The `enterprise/` package is a set of cross-cutting modules rather than a separate service: `guardrails.py` (`check_input` / `check_output`), `cost.py` (daily USD budget, `COST_BUDGET_USD_PER_DAY`), `monitoring.py`, `observability.py` (LangSmith and OTEL, enabled through settings), `hybrid_retrieval.py` (vector + keyword + neighborhood fused with reciprocal rank fusion), `workflows.py`, `evaluation.py`, and `ontology_registry.py` (tenant-scoped ontology versions). `routers/enterprise.py` exposes them.

**Documents.** `services/document_ingestor.py` chunks uploaded text, embeds each chunk, and links it to the nearest ontology concepts (`DocumentSection GROUNDS_IN OntologyConcept` in Neo4j). `routers/documents.py` serves that grounding for retrieval.

## Data and generated artifacts

- `data/sample_instances/*.ttl` are SHACL fixtures used by tests (valid and intentionally invalid).
- `validation_reports/` holds report output and is gitignored except for `.gitkeep`.
- `scripts/` contains ontology generation and data seeding (`generate_hc_ontology.py`, `add_data.py`) and setup scripts.
- `COURSE_SETUP.md`, `COURSE_STRUCTURE.md`, and `system_design.md` are course and design docs, not runtime config.
- `.github/modernize/` is editor tooling, not app code.
