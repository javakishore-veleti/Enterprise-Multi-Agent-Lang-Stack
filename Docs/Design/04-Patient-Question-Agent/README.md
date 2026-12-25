# 04 Patient question agent

The patient details page (`/patients/multi-million-search/<patient ID>`) has an "Ask about this patient" accordion. It has two kinds of question:

- **Fixed questions** (summary, diagnoses, treatment). Each one runs a fixed read-only Cypher query. No model is used. The answer text is built from the rows.
- **Free-text questions**. The v2 agent (LangGraph) reads the patient's record, then picks one tool per step, writes a short answer, and checks it against the records.

The v1 free-text agent is kept as a reference (its route is `agent-ask`). This page describes v2, the current path.

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/v2/neo4j/patients/{patient_id}` | One patient with stored fields and diagnoses. 404 when unknown. |
| `POST` | `/v2/neo4j/patients/{patient_id}/ask` | Fixed question. Body: `{"question_id": "summary" \| "diagnoses" \| "treatment"}`. |
| `POST` | `/v2/neo4j/patients/{patient_id}/agent-v2-ask` | Free-text question, v2 agent. Body: `{"question": "...", "llm_gate": false}`. `question` is 1 to 500 characters. `llm_gate` is optional and defaults to `false`; `true` uses the LLM question check as the first node (see below). |

Code: `health_care_ontology_app/services/patient_agent_v2.py` (agent), `services/patient_agent_common.py` (shared helpers), `services/patient_qa.py` (fixed questions), `routers/v2_neo4j_patients_search.py` (routes), `tests/test_patient_agent_v2.py` (tests).

## v1 (kept as a reference)

The first agent ran five steps: Ground, Generate, Validate, Execute, Answer. It read the patient's values twice (in Ground and in Execute) and used a hand-written schema. It is still in the code as a reference. The page uses v2, which replaces it.

## Where the schema comes from (v1 history; v2 reads it from Neo4j)

The schema text the model reads is written by hand in `services/patient_agent.py`:

- `SCHEMA`: the text in the prompt.
- `PROPERTIES`: the labels and properties the validator checks.
- `RELATIONSHIPS`: the relationship names the validator accepts.

These match the `MERGE` statements in `services/patient_loader.py`, which loads the batches. They are not read from Neo4j, not from the OWL file, and not from pySHACL. Nothing checks that the three copies still match the loader. If the loader changes and these don't, valid queries are rejected or new fields are missed.

**Planned fix:** ask Neo4j for its labels, properties and relationship types each time the agent runs (for example with `db.labels()`, `db.relationshipTypes()` and `db.schema.nodeTypeProperties()`), instead of keeping the three hand-written copies. Neo4j reports what is stored, so a property that no record has yet will not appear.

## Safety

- The model never chooses the patient. The patient ID is always the `$patient_id` parameter, set from the page URL.
- Only reads are allowed, and validation blocks anything else before Neo4j sees it.
- Validation checks structure and schema names. It does not check meaning, so a valid query can still answer the wrong question.

## Known limits

- The answers depend on the local model. In testing on the loaded data, `llama3.2:latest` and `mistral:latest` both wrote wrong queries for some questions. Validation caught the schema errors, but a wrong answer was still possible. `qwen2.5:latest` is the configured model and needs to be tested the same way.
- Only the free-text path goes through the agent. The fixed questions are plain queries and don't need a model.
- Nothing in this path measures answer quality yet. A test set of questions with expected answers is the next step.

## Checking it

Ask a question through the page, or call the endpoint directly:

```bash
curl -s -X POST "http://127.0.0.1:8000/v2/neo4j/patients/<patient_id>/agent-v2-ask" \
  -H "Content-Type: application/json" -d '{"question": "What diagnoses does this patient have?"}'
```

The response includes `answer`, `draft_answer`, `supported`, `check_reason`, `steps`, `cypher`, `rows`, `attempts`, `trace`, and `rejected`.

## v2 (current free-text path)

Endpoint: `POST /v2/neo4j/patients/{patient_id}/agent-v2-ask`. Code: `services/patient_agent_v2.py`. The page uses v2. v1 is kept as a reference and is not used by the page.

Architecture of `patient_agent_v2` (LangGraph graph: input gate, plan, act, answer, check):

```mermaid
flowchart TD
    Q["Question and patient ID (from the page URL)"] --> G0{"0 Input gate: keyword rules, or LLM when llm_gate is true"}
    G0 -->|not a question| J["Reply: please ask a question, with up to ten record-based questions; no tools run"]
    G0 -->|question| R["1 Read record: patient_facts (Neo4j, always first)"]
    R --> P{"2 Plan: LLM picks one tool"}
    P -->|diagnosis_lookup| D["Act: Neo4j diagnosis search"]
    P -->|concept_search| C["Act: embed question, query vector index"]
    P -->|run_cypher| W["Act: LLM writes Cypher"]
    W --> V{"Schema check"}
    V -->|rejected, up to 2 attempts| W
    V -->|accepted| X["Act: run Cypher with patient_id"]
    D --> O["Observations"]
    C --> O
    X --> O
    O -->|repeat, up to 4 steps| P
    P -->|finish, step limit, or repeated call| A["3 Answer: LLM drafts from observations"]
    A --> K{"4 Check: LLM says every fact is in the observations?"}
    K -->|yes| F["Final answer, steps and rows"]
    K -->|no| U["Replaced with 'could not confirm'; draft kept"]
    U --> F
```

What changed from v1:

- **Tool choice, one step at a time.** The first step always reads the patient's stored values (`patient_facts`). After that the model picks one tool per step: `diagnosis_lookup` (term), `concept_search`, `run_cypher` (a validated, patient-scoped query, written by the model), or `finish`. A call that repeats an earlier tool and arguments ends the loop. At most four steps.
- **Schema from Neo4j.** Labels, relationship types and properties come from `db.labels()`, `db.relationshipTypes()` and `db.schema.nodeTypeProperties()`, cached for five minutes. The hand-written copy is no longer used by v2. Neo4j reports only what is stored.
- **Input gate (step 0).** Two modes, chosen per request. The default is keyword rules (`looks_like_question`): a question mark, a question word, or a request word, with at least two words. With `llm_gate: true`, the first graph node asks the chat model whether the text asks for something about the patient, and it accepts any phrasing that does. If that model call fails, the question goes through (fail open); the planner rules and the answer check still apply. On rejection the reply asks for a question and lists up to ten questions built from this patient's record. The model writes them from the record's values; if its output is missing or unusable, the list is built from the same values without the model. The response carries `gate` (`mode`, `is_question`, `reason`, `fallback`), `input_rejected` and `suggestions`.
- **Planner search terms.** A `diagnosis_lookup` term must appear in the question. A term taken from the record ends the loop.
- **Answer check.** After the answer is written, a second model call checks it against the observations. An answer the check cannot support is replaced with "I could not confirm this answer from the patient's records", and the draft is kept in the response.
- **Refusals never count as a pass** in the question set.

Question set: `health_care_ontology_app/tests/patient_agent_eval/cases.json`. Run it against the live data (choose v1 or v2 with `--agent`; v2 is the default) with:

```bash
cd health_care_ontology_app
OLLAMA_MODEL=qwen2.5:latest ../.venv/bin/python scripts/eval_patient_agent.py
```

Result with `llama3.2:latest` on the loaded patient: 6 of 7 cases pass. The one miss is "Does this patient have hypertension?". The check refused the answer because the model could not phrase "no record of hypertension" in a way the check accepted. A stronger model is expected to do better; this has not been tested with `qwen2.5:latest`, which is not installed on the development machine.

## Chat history and timings

Each question and reply is saved as a turn on the local file system, one folder per patient:

```
~/runtime_data/Enterprise_AI_HealthCare_Ontology_App/Datasets/Agents_History/Patients_Chats/<patient_id>/chat_000001.jsonl
```

- Set `CHAT_HISTORY_DIR` to use another folder. Patient IDs are limited to letters, digits, `-` and `_`, so a folder name cannot leave this folder.
- A turn is two messages, the user's question and the agent's reply, numbered by `seq` (1, 2, 3, ...). A file holds at most 1000 messages; the next file starts after that.
- The reply's `timings` gives the seconds for the whole request (`total_seconds`) and for each node that ran (`gate`, `reject`, `plan`, `act`, `answer`, `check`). Nodes that ran more than once add up.
- `GET /v2/neo4j/patients/{patient_id}/chats?limit=10&offset=0` returns turns newest first, with `total_turns` for paging. The page shows the newest 10 and links to the full history.
- The store reads each patient's files in full on each request and locks only within one API process. It is fine for a local single user; it is not a shared store.

On the local model, the plan step is usually the slowest node, because the model is called once per step. Timings are shown so that this can be checked per question.

## Choosing the chat model per question

The patient chat has a "Chat model" dropdown. It lists the installed Ollama models that can chat (`GET /v2/system/ollama/chat-models`). Embedding models are left out, and the default is `OLLAMA_MODEL`.

- `POST agent-v2-ask` takes `model`. An unknown model is rejected with 422. The model runs the plan, gate, answer and check calls. The concept search still uses the embedding model.
- The model that ran is returned as `model` and stored on each agent message in the chat history.
- Feedback carries `model`. `GET /v2/feedback/summary` returns `by_model` counts, so answer quality can be compared between models.

To compare models, ask the same questions with each model, rate the answers, and read `by_model`. Run the eval set for each model as well.

## Observability

Three signals, all optional and off by default for traces.

**Traces (OpenTelemetry, OTLP over HTTP)**
- Turn on with `OTEL_ENABLED=true` and `OTEL_EXPORTER_OTLP_ENDPOINT=http://127.0.0.1:6006/v1/traces` (Arize Phoenix in the local LLM-ops stack). `OTEL_SERVICE_NAME` sets the service name.
- LangChain calls (the Ollama chat model) are traced automatically through OpenInference.
- Spans, by name:
  - `agent.node.<name>`: each multi-agent LangGraph node (planner, ontology, query, validation, human_gate, execution, response).
  - `agent.v2.gate` (LLM gate only), `agent.v2.plan`, `agent.v2.act` (attributes `agent.tool`, `agent.step`, `agent.rows`), `agent.v2.answer`, `agent.v2.check` (attribute `agent.supported`).
  - `neo4j.query` (attributes `db.system`, `db.label`: the first node label in the query, never its values).
- Spans never carry the question text, the patient ID or record values.

**Metrics (Prometheus)**
- `GET /metrics/prometheus` serves the text format. `GET /metrics` keeps its JSON shape.
- `healthcare_agent_steps_total{tool}`: v2 steps by tool.
- `healthcare_llm_call_seconds{component}`: LLM call duration. Components: `gate`, `plan`, `run_cypher`, `answer`, `check`, `planner`, `response`.
- `healthcare_agent_checks_total{outcome}`: `supported`, `not_supported`, `unchecked`.
- `OTEL_METRICS_ENABLED=false` stops recording.

**Ports**
- Phoenix UI and OTLP: 6006 (traces).
- The API: 8000. Prometheus scrapes `http://host.docker.internal:8000/metrics/prometheus` (or `127.0.0.1:8000` when Prometheus runs on the host).
- Grafana: 3000 (dashboards over Prometheus).

Tests: `tests/test_observability_llm.py` (span helper no-op when off, same v2 result when off, counters, the route, span attributes and absence of patient data).
